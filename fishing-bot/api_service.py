import logging
import random
import os
import re
import asyncio
import time
from collections import defaultdict
from datetime import datetime
from typing import Optional, List, Dict

import db as pgdb
import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Depends
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from sheets_handler import SheetsHandler
import post_parser as post_parser
import location_parser

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
API_HOST = os.getenv("HTTP_HOST", "0.0.0.0")
API_PORT = int(os.getenv("HTTP_PORT", "8080"))
SERVICE_VERSION = os.getenv("SERVICE_VERSION", "1.1.0")
CLEAR_DB_ON_START = os.getenv("CLEAR_DB_ON_START", "0") == "1"
ENABLE_DB_CLEANUP = os.getenv("ENABLE_DB_CLEANUP", "0") == "1"
SEARCH_SCAN_LIMIT = int(os.getenv("SEARCH_SCAN_LIMIT", "2000"))

# Политика актуальности постов.
# Актуальность считается только по published_at — системной дате Telegram message.date.
# Даты, написанные внутри текста поста, полностью игнорируются.
ACTIVE_POST_DAYS = int(os.getenv("ACTIVE_POST_DAYS", "7"))
ARCHIVE_POST_DAYS = int(os.getenv("ARCHIVE_POST_DAYS", "30"))
DELETE_POSTS_AFTER_DAYS = int(os.getenv("DELETE_POSTS_AFTER_DAYS", "90"))
ENABLE_EXPIRED_POST_DELETE = os.getenv("ENABLE_EXPIRED_POST_DELETE", "1") == "1"

SERVICE_ACCOUNT_FILE = "google-sheets-file.json"
SPREADSHEET_ID = os.getenv("SPREADSHEET_ID", "")

app = FastAPI(title="Fishing Info API")
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger("api_service")

# ── Базовая защита API (диплом) ───────────────────────────────────────────────
API_KEY = os.getenv("API_KEY", "")

def verify_api_key(request: Request):
    """Проверяет заголовок X-API-Key для методов, изменяющих данные."""
    if not API_KEY:
        logger.warning("API_KEY не задан — защита отключена")
        return
    key = request.headers.get("X-API-Key", "")
    if key != API_KEY:
        raise HTTPException(status_code=401, detail="Неверный или отсутствующий API-ключ")

# ── In-memory rate limiter (диплом, без Redis) ────────────────────────────────
# Хранит время запросов по IP: {endpoint: {ip: [timestamps]}}
_rate_store: Dict[str, Dict[str, List[float]]] = defaultdict(lambda: defaultdict(list))

def _make_rate_limiter(max_calls: int, window_seconds: int = 60):
    """Фабрика rate-limit зависимостей: max_calls запросов за window_seconds секунд."""
    def _limiter(request: Request):
        endpoint = request.url.path
        ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        cutoff = now - window_seconds
        bucket = _rate_store[endpoint][ip]
        # Удаляем старые записи
        _rate_store[endpoint][ip] = [t for t in bucket if t > cutoff]
        if len(_rate_store[endpoint][ip]) >= max_calls:
            raise HTTPException(
                status_code=429,
                detail=f"Слишком много запросов. Подождите {window_seconds} секунд."
            )
        _rate_store[endpoint][ip].append(now)
    return _limiter

rate_limit_register   = _make_rate_limiter(5,  60)   # 5/мин  — регистрация
rate_limit_profile    = _make_rate_limiter(10, 60)   # 10/мин — профиль / push-настройки
rate_limit_test_push  = _make_rate_limiter(3,  60)   # 3/мин  — тестовый push
rate_limit_search     = _make_rate_limiter(30, 60)   # 30/мин — поиск

def _is_configured(value: Optional[str]) -> bool:
    return bool((value or "").strip())

if not _is_configured(SPREADSHEET_ID):
    logger.warning("SPREADSHEET_ID is not configured. Google Sheets sync will be skipped.")
    sheets_handler = None
else:
    sheets_handler = SheetsHandler(SERVICE_ACCOUNT_FILE, SPREADSHEET_ID)

_cleanup_task: Optional[asyncio.Task] = None

@app.exception_handler(HTTPException)
async def http_exception_handler(_: Request, exc: HTTPException):
    return JSONResponse(
        status_code=exc.status_code,
        content={"ok": False, "error": str(exc.detail)}
    )

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError):
    logger.warning("Validation error: %s", exc.errors())
    return JSONResponse(
        status_code=422,
        content={"ok": False, "error": "Некорректный формат запроса"}
    )

@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled API exception: method=%s path=%s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"ok": False, "error": "Внутренняя ошибка сервиса"}
    )

FIREBASE_AVAILABLE = False
try:
    import firebase_admin
    from firebase_admin import credentials, messaging

    firebase_credentials_file = os.getenv("FIREBASE_CREDENTIALS", "")
    if firebase_credentials_file and os.path.exists(firebase_credentials_file):
        if not firebase_admin._apps:
            firebase_admin.initialize_app(credentials.Certificate(firebase_credentials_file))
        FIREBASE_AVAILABLE = True
        logger.info("Firebase Admin SDK is configured")
    else:
        logger.info("Firebase Admin SDK is not configured (credentials missing)")
except Exception as firebase_error:
    firebase_admin = None
    messaging = None
    logger.warning("Firebase Admin SDK initialization failed: %s", firebase_error.__class__.__name__)

RU_PHONE_RE = re.compile(r"^\+7\(\d{3}\)-\(\d{3}\)-\d{2}-\d{2}$")

ALLOWED_CITIES = [
    "Москва",
    "Санкт-Петербург",
    "Казань",
    "Новосибирск",
    "Екатеринбург",
    "Нижний Новгород",
    "Самара",
    "Ростов-на-Дону",
    "Владивосток",
    "Хабаровск",
    "Приморский край",
    "Хабаровский край",
    "Камчатский край",
    "Сахалинская область",
]

_API_BAIT_KEYWORDS = [
    "блесна", "воблер", "резина", "силикон", "джиг", "червь", "мотыль",
    "поппер", "раттлин", "пилькер", "колебалка", "вертушка", "икра", "креветка"
]

def _norm_city(value: str) -> str:
    return (value or "").strip()

def _validate_city(value: str) -> str:
    city = _norm_city(value)
    if not city:
        raise HTTPException(status_code=400, detail="Город/регион обязателен")
    return city

def _validate_phone(value: str) -> str:
    phone = (value or "").strip()
    if not RU_PHONE_RE.match(phone):
        raise HTTPException(status_code=400, detail="Неверный формат телефона. Нужно: +7(000)-(000)-00-00")
    return phone

async def _cleanup_posts():
    """TTL-очистка PostgreSQL: удаляет посты старше DELETE_POSTS_AFTER_DAYS."""
    ttl_seconds = DELETE_POSTS_AFTER_DAYS * 24 * 60 * 60
    cutoff_ts = int(datetime.now().timestamp()) - ttl_seconds
    await pgdb.ensure_schema()
    await pgdb.execute("DELETE FROM posts WHERE EXTRACT(EPOCH FROM published_at)::BIGINT < $1", cutoff_ts)

async def _clear_posts():
    await pgdb.ensure_schema()
    await pgdb.execute("DELETE FROM posts")

def _post_freshness_status(published_ts: int) -> str:
    """Возвращает статус поста по published_at / Telegram message.date."""
    if not published_ts:
        return "unknown"

    age_seconds = int(datetime.now().timestamp()) - int(published_ts)
    active_limit = ACTIVE_POST_DAYS * 24 * 60 * 60
    archive_limit = ARCHIVE_POST_DAYS * 24 * 60 * 60

    if age_seconds <= active_limit:
        return "active"
    if age_seconds <= archive_limit:
        return "archive"
    return "expired"

def _freshness_message(status: str) -> str:
    if status == "active":
        return "Найден актуальный пост"
    if status == "archive":
        return "Свежих постов нет, показан последний архивный пост"
    if status == "expired":
        return "Информация в посте устаревшая и не является актуальной"
    return "Дата публикации поста неизвестна"

def _normalize_status_filter(status_filter: Optional[str], include_expired: bool = False) -> str:
    """Фильтр выдачи для фронта.

    active — только свежие посты;
    archive — только архивные;
    active_archive — свежие + архивные;
    expired — только устаревшие;
    all — все статусы.
    """
    value = (status_filter or "").strip().lower()
    allowed = {"active", "archive", "active_archive", "expired", "all"}
    if value in allowed:
        return value
    return "all" if include_expired else "active_archive"

def _status_allowed(status: str, status_filter: str) -> bool:
    if status_filter == "active":
        return status == "active"
    if status_filter == "archive":
        return status == "archive"
    if status_filter == "active_archive":
        return status in {"active", "archive"}
    if status_filter == "expired":
        return status == "expired"
    if status_filter == "all":
        return status in {"active", "archive", "expired", "unknown"}
    return status in {"active", "archive"}

def _status_filter_label(status_filter: str) -> str:
    labels = {
        "active": "только свежие посты",
        "archive": "только архивные посты",
        "active_archive": "свежие и архивные посты",
        "expired": "только устаревшие посты",
        "all": "все типы постов",
    }
    return labels.get(status_filter, "свежие и архивные посты")

def _source_channel_display(chat_username: str = "", channel_title: str = "") -> str:
    username = (chat_username or "").strip()
    title = (channel_title or "").strip()
    if username and username != "unknown":
        return f"@{username}"
    return title or "Неизвестный канал"

def _safe_telegram_username(value: str = "") -> str:
    """Returns a value that is safe to use as a public Telegram username, or an empty string."""
    username = (value or "").strip().lstrip("@")
    if username.lower() == "unknown":
        return ""
    # Telegram public usernames use latin letters, digits and underscores, length 5-32.
    if re.fullmatch(r"[A-Za-z0-9_]{5,32}", username):
        return username
    return ""

def _post_link(chat_username: str = "", message_id: int | str = "", channel_title: str = "") -> str:
    username = _safe_telegram_username(chat_username)
    if not username:
        # Fallback when username is missing but title itself looks like Telegram username.
        username = _safe_telegram_username(channel_title)
    if username and message_id:
        return f"https://t.me/{username}/{message_id}"
    return ""

def _row_value(row, name: str, default=None):
    try:
        value = row[name]
    except (KeyError, IndexError, TypeError):
        return default
    return default if value is None else value

def _actual_post_unique_key(row) -> str:
    """Stable duplicate key for actual posts. Never uses an empty link as a key."""
    chat_id = _row_value(row, "chat_id", None)
    chat_username = str(_row_value(row, "chat_username", "") or "")
    channel_title = str(_row_value(row, "channel_title", "") or "")
    message_id = _row_value(row, "message_id", None)
    published_iso = str(_row_value(row, "published_iso", "") or "")
    text = str(_row_value(row, "text", "") or "")

    if chat_id and message_id:
        return f"chat:{chat_id}:{message_id}"
    username = _safe_telegram_username(chat_username)
    if username and message_id:
        return f"username:{username}:{message_id}"
    title = channel_title.strip()
    if title and message_id:
        return f"title:{title}:{message_id}"
    return f"fallback:{published_iso}:{text[:100]}"

async def _ensure_posts_schema():
    """Совместимое имя: инициализирует PostgreSQL-схему один раз на процесс."""
    await pgdb.ensure_schema()

async def _backfill_post_metadata(limit: int = 1000):
    """Заполняет регион/рыбу для старых записей без использования даты из текста."""
    await pgdb.ensure_schema()
    rows = await pgdb.fetch("""
        SELECT id, text, region_detected, fish_detected, region_id, fish_species_id,
               location_raw, location_normalized, location_type,
               location_region_name, location_area_name, location_place_name, geocode_query,
               latitude, longitude, map_location_id, location_confidence
        FROM posts
        WHERE region_detected IS NULL
           OR region_detected = ''
           OR fish_detected IS NULL
           OR fish_detected = ''
           OR region_id IS NULL
           OR fish_species_id IS NULL
           OR location_raw IS NULL
           OR location_raw = ''
           OR location_normalized IS NULL
           OR location_normalized = ''
           OR location_type IS NULL
           OR location_type = ''
           OR location_region_name IS NULL
           OR location_region_name = ''
           OR location_area_name IS NULL
           OR location_place_name IS NULL
           OR geocode_query IS NULL
           OR geocode_query = ''
           OR map_location_id IS NULL
           OR location_confidence IS NULL
           OR location_confidence = ''
           OR latitude IS NULL
           OR longitude IS NULL
        LIMIT $1
    """, limit)

    for row in rows:
        post_id = row["id"]
        text = row["text"]
        text = text or ""
        location_info = location_parser.extract_location(text)
        region_detected = (location_info.get("region_detected") or "").strip() or post_parser.extract_region_from_text(text)
        fish_detected = post_parser.extract_fish_from_text(text)
        location_parts = [str(part or "").strip() for part in (location_info.get("location_parts") or []) if str(part or "").strip()]
        location_components = await pgdb.resolve_location_components(
            location_parts=location_parts,
            region_hint=region_detected,
            conn=None,
        )
        region_id = row["region_id"] if row["region_id"] is not None else location_components.get("region_id")
        region_detected = (location_components.get("region_detected") or region_detected or "").strip()
        fish_species_id = row["fish_species_id"] if row["fish_species_id"] is not None else await pgdb.resolve_fish_species_id(fish_detected)
        location_raw = (location_info.get("location_raw") or "").strip()
        location_normalized = str(location_components.get("location_normalized") or location_info.get("location_normalized") or "").strip()
        location_type = str(location_components.get("location_type") or location_info.get("location_type") or "").strip()
        location_region_name = str(location_components.get("location_region_name") or "")
        location_area_name = str(location_components.get("location_area_name") or "")
        location_place_name = str(location_components.get("location_place_name") or "")
        geocode_query = str(location_components.get("geocode_query") or location_normalized or "")
        map_result = await pgdb.resolve_map_location(
            location_raw=location_raw,
            location_normalized=location_normalized,
            location_type=location_type,
            region_id=region_id,
            geocode_query=geocode_query,
            location_area_name=location_area_name,
            location_place_name=location_place_name,
            post_id=post_id,
            allow_geocode=True,
        )

        await pgdb.execute("""
            UPDATE posts
            SET region_detected = $1,
                fish_detected = $2,
                region_id = $3,
                fish_species_id = $4,
                location_raw = $5,
                location_normalized = $6,
                location_type = $7,
                location_region_name = $8,
                location_area_name = $9,
                location_place_name = $10,
                geocode_query = $11,
                latitude = CASE
                    WHEN COALESCE(location_confidence, '') = 'exact' AND latitude IS NOT NULL AND longitude IS NOT NULL THEN latitude
                    ELSE COALESCE($12, latitude)
                END,
                longitude = CASE
                    WHEN COALESCE(location_confidence, '') = 'exact' AND latitude IS NOT NULL AND longitude IS NOT NULL THEN longitude
                    ELSE COALESCE($13, longitude)
                END,
                map_location_id = CASE
                    WHEN COALESCE(location_confidence, '') = 'exact' AND map_location_id IS NOT NULL THEN map_location_id
                    ELSE COALESCE($14, map_location_id)
                END,
                location_confidence = CASE
                    WHEN COALESCE(location_confidence, '') = 'exact' AND latitude IS NOT NULL AND longitude IS NOT NULL THEN location_confidence
                    ELSE COALESCE(NULLIF($15, ''), location_confidence, 'unknown')
                END
            WHERE id = $16
        """, region_detected, fish_detected, region_id, fish_species_id, location_raw, location_normalized, location_type, location_region_name, location_area_name, location_place_name, geocode_query, map_result.get("latitude"), map_result.get("longitude"), map_result.get("map_location_id"), map_result.get("confidence") or "unknown", post_id)

    if rows:
        logger.info(f"✅ Обновлены регион/рыба старых постов: {len(rows)}")

async def _sync_pending_users_to_sheets(limit: int = 100):
    """Пытается досинхронизировать пользователей с Google Sheets. Ошибки не валят API."""
    if not _is_configured(SPREADSHEET_ID):
        return
    try:
        pending = await pgdb.get_pending_sheet_users(limit)
        if not pending:
            logger.debug("Sheets sync queue is empty")
            return
        for user in pending:
            result = sheets_handler.upsert_user(
                user_id=user["id"],
                name=user["name"],
                phone=user["phone"],
                city=user.get("city") or "",
                fish=user.get("fish") or "",
                created_at=user.get("created_at"),
            )
            await pgdb.mark_user_sheet_sync(
                user["id"],
                bool(result.get("ok")),
                result.get("error", "")
            )
    except Exception:
        logger.exception("Background Google Sheets sync failed")

async def _sheets_sync_loop():
    if not _is_configured(SPREADSHEET_ID):
        return
    while True:
        await asyncio.sleep(60)
        await _sync_pending_users_to_sheets()

async def _cleanup_loop():
    try:
        while True:
            try:
                await _cleanup_posts()
            except Exception:
                logger.exception("Background DB cleanup failed")
            await asyncio.sleep(24 * 60 * 60)
    except asyncio.CancelledError:
        logger.info("Cleanup loop cancelled")
        raise

class QueryIn(BaseModel):
    region: str = Field(..., max_length=200)
    fish: str = Field(..., max_length=200)
    status_filter: Optional[str] = "active"
    include_expired: Optional[bool] = False
    target_date: Optional[str] = ""
    send_to_telegram: Optional[bool] = False
    telegram_chat_id: Optional[int] = None

class RegisterIn(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    phone: str = Field(..., max_length=20)
    city: str = Field(..., min_length=1, max_length=100)
    fish: str = Field("", max_length=100)
    telegram_chat_id: Optional[int] = None

class KeywordSearchIn(BaseModel):
    keywords: List[str] = Field(default_factory=list)
    status_filter: Optional[str] = "active_archive"
    include_expired: Optional[bool] = False

class KeywordSearchOut(BaseModel):
    found: bool
    date: Optional[str] = None  # обратная совместимость: системная дата публикации
    published_date: Optional[str] = None
    catch_date: Optional[str] = None  # больше не рассчитывается из текста
    freshness_status: Optional[str] = None
    is_archive: bool = False
    text: Optional[str] = None
    link: Optional[str] = None
    source_channel: Optional[str] = None
    location_raw: Optional[str] = None
    location_normalized: Optional[str] = None
    location_type: Optional[str] = None
    location_region_name: Optional[str] = None
    location_area_name: Optional[str] = None
    location_place_name: Optional[str] = None
    geocode_query: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location_confidence: Optional[str] = None
    map_location_id: Optional[int] = None
    region_id: Optional[int] = None
    fish_species_id: Optional[int] = None
    matched_keywords: List[str] = Field(default_factory=list)

class ActualPostItem(BaseModel):
    title: str = ""
    summary: str = ""
    region: str = ""
    fish: str = ""
    published_date: str = ""
    source_channel: str = ""
    link: str = ""
    location_raw: str = ""
    location_normalized: str = ""
    location_type: str = ""
    location_region_name: str = ""
    location_area_name: str = ""
    location_place_name: str = ""
    geocode_query: str = ""
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location_confidence: str = ""
    map_location_id: Optional[int] = None
    region_id: Optional[int] = None
    fish_species_id: Optional[int] = None

class ActualPostsOut(BaseModel):
    found: bool
    message: str = ""
    posts: List[ActualPostItem] = Field(default_factory=list)

class GearItem(BaseModel):
    title: str = ""
    link: str = ""
    image_url: str = ""

class GearRecommendationsOut(BaseModel):
    found: bool
    message: str = ""
    items: List[GearItem] = Field(default_factory=list)

class UpdateProfileIn(BaseModel):
    user_id: str = Field("", max_length=100)
    device_id: str = Field("", max_length=100)
    name: str = Field("", max_length=100)
    city: str = Field("", max_length=100)
    fish: str = Field("", max_length=100)

class UpdateProfileOut(BaseModel):
    ok: bool
    user_id: str = ""
    error: str = ""

class UpdatePushSettingsIn(BaseModel):
    user_id: str = Field("", max_length=100)
    device_id: str = Field("", max_length=100)
    notifications_enabled: bool = False
    fcm_token: Optional[str] = Field("", max_length=4096)

class UpdatePushSettingsOut(BaseModel):
    ok: bool
    user_id: str = ""
    error: str = ""

def _resolve_user_identifier(user_id: Optional[str], device_id: Optional[str]) -> str:
    candidate_user_id = (user_id or "").strip()
    if candidate_user_id:
        return candidate_user_id
    return (device_id or "").strip()

def _placeholder_phone(user_id: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_-]", "", (user_id or "").strip())
    safe = safe[:48] if safe else "unknown"
    return f"autogen_{safe}"

async def _ensure_user_exists_for_mobile_update(user_id: str, name: str = "", city: str = "", fish: str = "") -> None:
    existing = await pgdb.fetchrow("SELECT id FROM users WHERE id = $1", user_id)
    if existing:
        return

    fallback_name = (name or "").strip() or "FishFinder User"
    fallback_city = (city or "").strip() or "City not set"
    fallback_fish = (fish or "").strip()

    await pgdb.execute(
        """
        INSERT INTO users (id, phone, name, city, fish, sheets_sync_status, sheets_last_error, updated_at)
        VALUES ($1, $2, $3, $4, $5, 'pending', '', NOW())
        ON CONFLICT (id) DO NOTHING
        """,
        user_id,
        _placeholder_phone(user_id),
        fallback_name,
        fallback_city,
        fallback_fish,
    )

def _api_clean_text_lines(text: str) -> List[str]:
    if not text:
        return []
    lines = []
    for line in text.splitlines():
        value = line.strip("•-–— \t")
        if value:
            lines.append(value)
    return lines

def _api_first_matching_line(lines: List[str], keywords: List[str]) -> str:
    for line in lines:
        lower = line.lower()
        if any(keyword in lower for keyword in keywords):
            return line
    return ""

def _api_extract_bait(text: str) -> str:
    lower = (text or "").lower()
    found = [bait for bait in _API_BAIT_KEYWORDS if bait in lower]
    if found:
        return ", ".join(dict.fromkeys(found))
    return "Не указано в посте"

def _api_extract_post_details(text: str, region: str, fish: str) -> Dict[str, str]:
    lines = _api_clean_text_lines(text)
    joined = " ".join(lines)

    title = "Рыболовная сводка"
    if lines:
        first_line = lines[0]
        if len(first_line) <= 120:
            title = first_line
        else:
            title = first_line[:117] + "..."

    summary = "Информация не найдена"
    if lines:
        summary_source = " ".join(lines[:2])
        summary = summary_source[:220] + ("..." if len(summary_source) > 220 else "")

    place = _api_first_matching_line(lines, [
        "место", "район", "локац", "бухт", "залив", "река", "озер",
        "озеро", "водохранилищ", "пролив", "берег", "участок", "точка"
    ])
    if not place:
        place = region

    bite = _api_first_matching_line(lines, [
        "клев", "клюет", "клюёт", "улов", "активн", "поклев", "поклёв",
        "выход", "ловится", "ловят"
    ])
    if not bite:
        bite = "По посту нет явного описания активности клёва"

    recommendation = _api_first_matching_line(lines, [
        "рекоменду", "совет", "лучше", "стоит", "можно", "оптималь",
        "выходить", "ехать", "работает"
    ])
    if not recommendation:
        recommendation = "Рекомендуется проверить полный текст поста"

    bait = _api_extract_bait(text)

    return {
        "title": title,
        "summary": summary,
        "place": place,
        "bait": bait,
        "bite": bite,
        "recommendation": recommendation,
        "full_text": joined if joined else text,
        "fish_detected": fish
    }

@app.on_event("startup")
async def startup():
    logger.info(
        "Service startup: name=Fishing Info API version=%s host=%s port=%s",
        SERVICE_VERSION, API_HOST, API_PORT
    )
    logger.info(
        "Config flags: project_id=%s bot_token=%s sheets_credentials=%s firebase_credentials=%s",
        "set" if _is_configured(os.getenv("PROJECT_ID")) else "missing",
        "set" if _is_configured(BOT_TOKEN) else "missing",
        "set" if os.path.exists(SERVICE_ACCOUNT_FILE) else "missing",
        "set" if _is_configured(os.getenv("FIREBASE_CREDENTIALS")) else "missing",
    )

    try:
        await _ensure_posts_schema()
        await _backfill_post_metadata()
        await pgdb.backfill_post_map_locations(limit=100)
        await _sync_pending_users_to_sheets()
        asyncio.create_task(_sheets_sync_loop())

        if CLEAR_DB_ON_START:
            logger.info("CLEAR_DB_ON_START is enabled, cleaning posts table")
            await _clear_posts()
        elif ENABLE_EXPIRED_POST_DELETE or ENABLE_DB_CLEANUP:
            logger.info("TTL cleanup is enabled: deleting posts older than %s days", DELETE_POSTS_AFTER_DAYS)
            await _cleanup_posts()
            global _cleanup_task
            if _cleanup_task is None or _cleanup_task.done():
                _cleanup_task = asyncio.create_task(_cleanup_loop())
        else:
            logger.info(
                "Post auto-delete is disabled: active <= %s days, archive <= %s days, expired > %s days",
                ACTIVE_POST_DAYS,
                ARCHIVE_POST_DAYS,
                ARCHIVE_POST_DAYS,
            )
    except Exception:
        logger.exception("Startup initialization failed")
        raise

@app.get("/cities")
async def get_cities():
    return {"cities": ALLOWED_CITIES}

@app.get("/search_options")
async def get_search_options():
    """
    Returns available regions and fish species for AutoCompleteTextView dropdowns
    in the Android app. Data is fetched exclusively from real posts, respecting
    the current search constraints.
    """
    try:
        rows = await pgdb.fetch(
            """
            SELECT location_raw, region_detected, fish_detected
            FROM posts
            WHERE text IS NOT NULL AND BTRIM(text) != ''
            ORDER BY published_at DESC NULLS LAST
            LIMIT $1
            """, SEARCH_SCAN_LIMIT
        )
    except Exception:
        logger.exception("Failed to fetch search options from DB")
        raise HTTPException(status_code=503, detail="Сервис временно недоступен")

    # Технические заглушки, которые не должны показываться
    stubs = {"unknown", "не определено", "нет", "не указано", "неизвестно"}

    def normalize_for_dedup(s: str) -> str:
        return s.lower().replace("ё", "е")

    seen_regions: set[str] = set()
    regions_list = []

    seen_fish: set[str] = set()
    fish_list = []

    # Разбивка для рыбы: запятая, точка с запятой, перенос строки, слэш
    fish_split_regex = re.compile(r'[,;\n/]')

    for row in rows:
        raw_loc = (row["location_raw"] or "").strip()
        reg_det = (row["region_detected"] or "").strip()

        # Фактическое найденное значение места имеет приоритет
        if raw_loc:
            places = [p.strip() for p in raw_loc.split(',')]
        elif reg_det:
            places = [reg_det]
        else:
            places = []

        for place in places:
            if place:
                norm_place = normalize_for_dedup(place)
                if norm_place not in stubs and norm_place not in seen_regions:
                    seen_regions.add(norm_place)
                    regions_list.append({"name": place, "norm": norm_place})

        fishes_raw = (row["fish_detected"] or "").strip()
        if fishes_raw:
            for part in fish_split_regex.split(fishes_raw):
                fish_part = part.strip()
                if fish_part:
                    norm_fish = normalize_for_dedup(fish_part)
                    if norm_fish not in stubs and norm_fish not in seen_fish:
                        seen_fish.add(norm_fish)
                        fish_list.append({"name": fish_part, "norm": norm_fish})

    # Сортировка по нормализованному алфавиту
    regions_list.sort(key=lambda x: x["norm"])
    fish_list.sort(key=lambda x: x["norm"])

    # Формируем ответ с последовательными временными ID
    regions = [{"id": i + 1, "name": r["name"]} for i, r in enumerate(regions_list)]
    fish = [{"id": i + 1, "name": f["name"]} for i, f in enumerate(fish_list)]

    return {"regions": regions, "fish": fish}

@app.get("/actual_posts", response_model=ActualPostsOut)
async def actual_posts():
    """Возвращает до 4 разных актуальных постов для главного экрана."""
    try:
        rows = await pgdb.fetch(
            """
            SELECT
                c.telegram_chat_id AS chat_id,
                c.username AS chat_username,
                c.title AS channel_title,
                p.message_id,
                p.text,
                p.published_at::text AS published_iso,
                EXTRACT(EPOCH FROM p.published_at)::BIGINT AS published_ts,
                p.region_detected,
                p.fish_detected,
                p.region_id,
                p.fish_species_id,
                p.location_raw,
                p.location_normalized,
                p.location_type,
                p.location_region_name,
                p.location_area_name,
                p.location_place_name,
                p.geocode_query,
                p.location_confidence,
                p.latitude,
                p.longitude
                ,p.map_location_id
            FROM posts p
            JOIN telegram_channels c ON c.id = p.telegram_channel_id
            WHERE p.text IS NOT NULL AND BTRIM(p.text) != ''
            ORDER BY p.published_at DESC NULLS LAST
            LIMIT 300
            """
        )
    except Exception:
        logger.exception("Failed to fetch actual posts")
        raise HTTPException(status_code=503, detail="Сервис временно недоступен")

    active_rows = []
    other_rows = []
    for row in rows:
        published_ts = int(row["published_ts"] or 0)
        status = _post_freshness_status(published_ts)
        if status == "active":
            active_rows.append(row)
        else:
            other_rows.append(row)
    active_pool = list(active_rows)
    other_pool = list(other_rows)
    random.shuffle(active_pool)
    random.shuffle(other_pool)
    candidate_rows = active_pool + other_pool

    posts: List[ActualPostItem] = []
    used_keys = set()
    skipped_duplicates = 0
    empty_link_count = 0
    selected_before_dedupe = min(len(candidate_rows), 4)

    for row in candidate_rows:
        if len(posts) >= 4:
            break

        unique_key = _actual_post_unique_key(row)
        if unique_key in used_keys:
            skipped_duplicates += 1
            continue
        used_keys.add(unique_key)

        link = _post_link(row["chat_username"], row["message_id"], row["channel_title"])
        if not link:
            empty_link_count += 1

        text = row["text"] or ""
        region_detected = row["region_detected"] or ""
        fish_detected = row["fish_detected"] or ""
        parsed = _api_extract_post_details(text, region_detected, fish_detected)
        posts.append(ActualPostItem(
            title=parsed.get("title") or "Актуальный рыболовный пост",
            summary=parsed.get("summary") or text[:180],
            region=parsed.get("region_detected") or region_detected,
            fish=parsed.get("fish_detected") or fish_detected,
            published_date=row["published_iso"] or "",
            source_channel=_source_channel_display(row["chat_username"], row["channel_title"]),
            link=link,
            location_raw=row["location_raw"] or "",
            location_normalized=row["location_normalized"] or "",
            location_type=row["location_type"] or "",
            location_region_name=row["location_region_name"] or "",
            location_area_name=row["location_area_name"] or "",
            location_place_name=row["location_place_name"] or "",
            geocode_query=row["geocode_query"] or "",
            location_confidence=row["location_confidence"] or "unknown",
            latitude=row["latitude"],
            longitude=row["longitude"],
            map_location_id=row["map_location_id"],
            region_id=row["region_id"],
            fish_species_id=row["fish_species_id"],
        ))

    logger.info(
        "actual_posts: total_candidates=%s active_count=%s other_count=%s selected_before_dedupe=%s "
        "returned_count=%s skipped_duplicates=%s empty_link_count=%s",
        len(rows), len(active_rows), len(other_rows), selected_before_dedupe,
        len(posts), skipped_duplicates, empty_link_count,
    )

    return ActualPostsOut(
        found=bool(posts),
        message="Найдены актуальные посты" if posts else "Постов для главного экрана пока нет",
        posts=posts,
    )

async def _fetch_og_image(link: str) -> str:
    """Пробует взять картинку ссылки из OpenGraph/Twitter meta. Если её нет — вернёт пустую строку."""
    try:
        headers = {"User-Agent": "FishFinder/1.0"}
        async with httpx.AsyncClient(timeout=4, follow_redirects=True, headers=headers) as client:
            response = await client.get(link)
        html = response.text or ""
        patterns = [
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
            r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)["\']',
            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']twitter:image["\']',
        ]
        for pattern in patterns:
            match = re.search(pattern, html, flags=re.IGNORECASE)
            if match:
                return match.group(1).strip()
    except Exception:
        return ""
    return ""

def _gear_title_from_link(link: str, text: str) -> str:
    lines = _api_clean_text_lines(text or "")
    for line in lines:
        if link in line:
            clean = line.replace(link, "").strip(" —–-:•")
            if clean:
                return clean[:80]
    domain = re.sub(r"^https?://", "", link).split("/")[0]
    return f"Рекомендация снастей: {domain}"

@app.get("/gear_recommendations", response_model=GearRecommendationsOut)
async def gear_recommendations():
    """Берёт внешние ссылки из постов и превращает их в кликабельные рекомендации снастей."""
    try:
        rows = await pgdb.fetch(
            """
            SELECT text, published_at
            FROM posts
            WHERE text IS NOT NULL AND BTRIM(text) != ''
            ORDER BY published_at DESC NULLS LAST
            LIMIT 400
            """
        )
    except Exception:
        logger.exception("Failed to fetch gear recommendations source posts")
        raise HTTPException(status_code=503, detail="Сервис временно недоступен")

    def is_bad_gear_item(link: str, title: str, text: str) -> bool:
        check = f"{link} {title} {text}".lower()
        bad_markers = (
            "private static final",
            "base_url",
            "localhost",
            "127.0.0.1",
            "10.80.202.68",
            "10.134.69.68",
            ":8080",
        )
        return any(marker in check for marker in bad_markers)
    random.shuffle(rows)

    items: List[GearItem] = []
    used = set()

    for row in rows:
        text = row["text"] or ""

        for link in post_parser.extract_links(text):
            title = _gear_title_from_link(link, text)

            if is_bad_gear_item(link, title, text):
                continue

            if link in used:
                continue

            used.add(link)
            image_url = await _fetch_og_image(link)

            items.append(GearItem(
                title=title,
                link=link,
                image_url=image_url,
            ))

            if len(items) >= 4:
                return GearRecommendationsOut(
                    found=True,
                    message="Рекомендации собраны из ссылок постов",
                    items=items,
                )

    if not items:
        items.append(GearItem(
            title="Подбор снастей будет добавлен",
            link="",
            image_url="",
        ))

    return GearRecommendationsOut(
        found=bool(items),
        message="Ссылок для рекомендаций пока нет" if not items else "Рекомендации собраны из ссылок постов",
        items=items,
    )

@app.post("/search_posts", response_model=KeywordSearchOut, dependencies=[Depends(rate_limit_search)])
async def search_posts(payload: KeywordSearchIn):
    keywords = [k.strip().casefold() for k in payload.keywords if k and k.strip()]
    if not keywords:
        raise HTTPException(status_code=400, detail="keywords обязательны")
    keyword_patterns = [f"%{k}%" for k in keywords]

    status_filter = _normalize_status_filter(payload.status_filter, bool(payload.include_expired))

    try:
        rows = await pgdb.fetch(
            """
            SELECT
                c.telegram_chat_id AS chat_id,
                c.username AS chat_username,
                c.title AS channel_title,
                p.message_id,
                p.text,
                p.published_at::text AS published_iso,
                EXTRACT(EPOCH FROM p.published_at)::BIGINT AS published_ts,
                p.region_detected,
                p.fish_detected,
                p.region_id,
                p.fish_species_id,
                p.location_raw,
                p.location_normalized,
                p.location_type,
                p.location_region_name,
                p.location_area_name,
                p.location_place_name,
                p.geocode_query,
                p.location_confidence,
                p.latitude,
                p.longitude
                ,p.map_location_id,
                ml.name AS map_location_name,
                ml.aliases AS map_location_aliases
            FROM posts p
            JOIN telegram_channels c ON c.id = p.telegram_channel_id
            LEFT JOIN map_locations ml ON ml.id = p.map_location_id
            WHERE
                p.text ILIKE ANY($1::text[])
                OR p.region_detected ILIKE ANY($1::text[])
                OR p.fish_detected ILIKE ANY($1::text[])
                OR p.location_raw ILIKE ANY($1::text[])
                OR p.location_normalized ILIKE ANY($1::text[])
                OR p.location_region_name ILIKE ANY($1::text[])
                OR p.location_area_name ILIKE ANY($1::text[])
                OR p.location_place_name ILIKE ANY($1::text[])
                OR p.geocode_query ILIKE ANY($1::text[])
                OR c.title ILIKE ANY($1::text[])
                OR c.username ILIKE ANY($1::text[])
                OR COALESCE(ml.name, '') ILIKE ANY($1::text[])
                OR EXISTS (
                    SELECT 1
                    FROM unnest(COALESCE(ml.aliases, '{}'::text[])) AS alias
                    WHERE alias ILIKE ANY($1::text[])
                )
            ORDER BY p.published_at DESC NULLS LAST
            LIMIT 500
            """,
            keyword_patterns,
        )
    except Exception:
        logger.exception("Failed to run keyword search query")
        raise HTTPException(status_code=503, detail="Сервис временно недоступен")

    best = None
    best_score = -1
    best_matched: List[str] = []

    for row in rows:
        searchable_parts = [
            row["text"] or "",
            row["region_detected"] or "",
            row["fish_detected"] or "",
            row["location_raw"] or "",
            row["location_normalized"] or "",
            row["location_region_name"] or "",
            row["location_area_name"] or "",
            row["location_place_name"] or "",
            row["geocode_query"] or "",
            row["channel_title"] or "",
            row["chat_username"] or "",
            row["map_location_name"] or "",
            " ".join(row["map_location_aliases"] or []),
        ]
        search_blob = " ".join(searchable_parts).casefold()
        matched = [k for k in keywords if k in search_blob]
        if not matched:
            continue

        published_ts = int(row["published_ts"] or 0)
        freshness_status = _post_freshness_status(published_ts)
        if not _status_allowed(freshness_status, status_filter):
            continue

        match_score = len(matched) * 10
        status_score = 2 if freshness_status == "active" else 1
        score = match_score + status_score + (published_ts / 10_000_000_000)

        if score > best_score:
            best_score = score
            best = row, freshness_status
            best_matched = matched

    if not best:
        return KeywordSearchOut(found=False)

    row, freshness_status = best
    published_date = row["published_iso"] or ""
    link = _post_link(row["chat_username"], row["message_id"], row["channel_title"]) or None
    return KeywordSearchOut(
        found=True,
        date=published_date,
        published_date=published_date,
        catch_date=None,
        freshness_status=freshness_status,
        is_archive=freshness_status == "archive",
        text=row["text"] or "",
        link=link,
        source_channel=_source_channel_display(row["chat_username"], row["channel_title"]),
        location_raw=row["location_raw"] or "",
        location_normalized=row["location_normalized"] or "",
        location_type=row["location_type"] or "",
        location_region_name=row["location_region_name"] or "",
        location_area_name=row["location_area_name"] or "",
        location_place_name=row["location_place_name"] or "",
        geocode_query=row["geocode_query"] or "",
        location_confidence=row["location_confidence"] or "unknown",
        latitude=row["latitude"],
        longitude=row["longitude"],
        map_location_id=row["map_location_id"],
        region_id=row["region_id"],
        fish_species_id=row["fish_species_id"],
        matched_keywords=best_matched,
    )

@app.get("/search_posts", response_model=KeywordSearchOut, include_in_schema=False, dependencies=[Depends(rate_limit_search)])
async def search_posts_get(
    q: str,
    status_filter: str = "active_archive",
    include_expired: bool = False,
):
    payload = KeywordSearchIn(
        keywords=[q],
        status_filter=status_filter,
        include_expired=include_expired,
    )
    return await search_posts(payload)

async def send_msg_via_bot(chat_id: int, text: str):
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML"
        }
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(url, json=payload)
            result = response.json()

            if result.get("ok"):
                logger.info(f"📨 Сообщение отправлено в Telegram chat {chat_id}")
            else:
                logger.error(f"❌ Ошибка отправки в Telegram: {result}")

            return result
    except Exception:
        logger.exception("Telegram send message failed")
        return {"ok": False, "error": "telegram_send_failed"}

@app.post("/get_fishing_info", dependencies=[Depends(rate_limit_search)])
async def get_fishing_info(q: QueryIn):
    region = (q.region or "").strip()
    fish = (q.fish or "").strip()

    if not region or not fish:
        raise HTTPException(status_code=400, detail="Параметры region и fish обязательны")

    status_filter = _normalize_status_filter(q.status_filter, bool(q.include_expired))

    logger.info("==================================================")
    target_date = (q.target_date or "").strip()
    logger.info(f"Пришёл запрос: region='{region}', fish='{fish}', status_filter='{status_filter}', target_date='{target_date}'")
    logger.info("База данных: PostgreSQL")

    try:
        rows = await pgdb.fetch("""
            SELECT
                c.telegram_chat_id AS chat_id,
                c.username AS chat_username,
                c.title AS channel_title,
                p.message_id,
                p.text,
                p.published_at::text AS published_iso,
                EXTRACT(EPOCH FROM p.published_at)::BIGINT AS published_ts,
                p.region_detected,
                p.fish_detected,
                p.region_id,
                p.fish_species_id,
                p.location_raw,
                p.location_normalized,
                p.location_type,
                p.location_region_name,
                p.location_area_name,
                p.location_place_name,
                p.geocode_query,
                p.location_confidence,
                p.latitude,
                p.longitude
                ,p.map_location_id
            FROM posts p
            JOIN telegram_channels c ON c.id = p.telegram_channel_id
            WHERE p.text IS NOT NULL AND BTRIM(p.text) != ''
            ORDER BY p.published_at DESC NULLS LAST
            LIMIT $1
        """, SEARCH_SCAN_LIMIT)
    except Exception:
        logger.exception("Failed to fetch posts for fishing info search")
        raise HTTPException(status_code=503, detail="Сервис временно недоступен")

    logger.info(f"📊 Всего постов в БД: {len(rows)}")
    if len(rows) >= SEARCH_SCAN_LIMIT:
        logger.info("Search scan reached configured cap: %s rows", SEARCH_SCAN_LIMIT)

    candidates = []
    skipped_no_region = 0
    skipped_no_fish = 0

    for row in rows:
        text_value = row["text"] or ""
        detected_region = row["region_detected"] or post_parser.extract_region_from_text(text_value)
        detected_fish = row["fish_detected"] or post_parser.extract_fish_from_text(text_value)

        # У пользователя может быть несколько регионов и несколько рыб.
        # Совпадение засчитывается, если регион поста есть среди регионов пользователя
        # и хотя бы одна рыба из поста есть среди любимых рыб пользователя.
        if not post_parser.matches_region(text_value, region, detected_region):
            skipped_no_region += 1
            continue

        if not post_parser.matches_fish(text_value, fish, detected_fish):
            skipped_no_fish += 1
            continue

        published_ts = int(row["published_ts"] or 0)
        published_iso = row["published_iso"] or ""
        freshness_status = _post_freshness_status(published_ts)

        if target_date and not published_iso.startswith(target_date):
            continue
        if not _status_allowed(freshness_status, status_filter):
            continue

        candidates.append((
            published_ts, freshness_status, row["chat_username"], row["channel_title"], row["message_id"],
            text_value, published_iso, detected_region, detected_fish,
            row["region_id"], row["fish_species_id"],
            row["location_raw"], row["location_normalized"], row["location_type"],
            row["location_region_name"], row["location_area_name"], row["location_place_name"], row["geocode_query"],
            row["location_confidence"], row["latitude"], row["longitude"], row["map_location_id"]
        ))

    logger.info(
        "Фильтр: candidates=%s, no_region=%s, no_fish=%s",
        len(candidates), skipped_no_region, skipped_no_fish
    )

    if not candidates:
        logger.info("❌ Ничего не найдено по региону + рыбе")
        return {
            "found": False,
            "message": f"По вашему запросу не найден пост в режиме: {_status_filter_label(status_filter)}" + (f" за дату {target_date}." if target_date else "."),
            "title": "",
            "summary": "",
            "place": "",
            "bait": "",
            "bite": "",
            "recommendation": "",
            "date": "",
            "published_date": "",
            "catch_date": "",
            "freshness_status": "",
            "is_archive": False,
            "relevance_note": "",
            "region": region,
            "fish": fish,
            "text": "",
            "link": "",
            "source_channel": "",
            "location_raw": "",
            "location_normalized": "",
            "location_type": "",
            "location_region_name": "",
            "location_area_name": "",
            "location_place_name": "",
            "geocode_query": "",
            "location_confidence": "unknown",
            "latitude": None,
            "longitude": None,
            "map_location_id": None,
            "region_id": None,
            "fish_species_id": None,
            "full_text": ""
        }

    active_candidates = [item for item in candidates if item[1] == "active"]
    archive_candidates = [item for item in candidates if item[1] == "archive"]
    if status_filter == "active_archive":
        selected_pool = active_candidates if active_candidates else archive_candidates
    else:
        selected_pool = candidates
    selected_pool.sort(key=lambda item: item[0], reverse=True)

    (
        published_ts,
        freshness_status,
        chat_username,
        channel_title,
        message_id,
        text,
        published_iso,
        detected_region,
        detected_fish,
        region_id,
        fish_species_id,
        location_raw,
        location_normalized,
        location_type,
        location_region_name,
        location_area_name,
        location_place_name,
        geocode_query,
        location_confidence,
        latitude,
        longitude,
        map_location_id,
    ) = selected_pool[0]

    link = _post_link(chat_username, message_id, channel_title) or "Ссылка недоступна"

    logger.info(f"✅ Найден самый свежий подходящий пост: {link}")
    logger.info(f"📅 Дата публикации Telegram: {published_iso}")
    logger.info("📝 Текст найденного поста:\n%s", text)

    parsed = post_parser.extract_post_details(text, detected_region or region, detected_fish or fish)

    return {
        "found": True,
        "message": _freshness_message(freshness_status),
        "date": published_iso,
        "published_date": published_iso,
        "catch_date": "",
        "freshness_status": freshness_status,
        "is_archive": freshness_status == "archive",
        "relevance_note": _freshness_message(freshness_status),
        "region": parsed.get("region_detected") or detected_region or region,
        "fish": parsed.get("fish_detected") or detected_fish or fish,
        "text": text,
        "link": link,
        "source_channel": _source_channel_display(chat_username, channel_title),
        "location_raw": location_raw or "",
        "location_normalized": location_normalized or "",
        "location_type": location_type or "",
        "location_region_name": location_region_name or "",
        "location_area_name": location_area_name or "",
        "location_place_name": location_place_name or "",
        "geocode_query": geocode_query or "",
        "location_confidence": (location_confidence or "unknown"),
        "latitude": latitude,
        "longitude": longitude,
        "map_location_id": map_location_id,
        "region_id": region_id,
        "fish_species_id": fish_species_id,
        "title": parsed["title"],
        "summary": parsed["summary"],
        "place": parsed["place"],
        "bait": parsed["bait"],
        "bite": parsed["bite"],
        "recommendation": parsed["recommendation"],
        "full_text": parsed["full_text"]
    }

@app.post("/register_user", dependencies=[Depends(verify_api_key), Depends(rate_limit_register)])
async def register_user(data: RegisterIn):
    try:
        city = _validate_city(data.city)
        phone = _validate_phone(data.phone)
        name = (data.name or "").strip()
        fish = (data.fish or "").strip()
        if not name:
            raise HTTPException(status_code=400, detail="Имя обязательно")

        logger.info("📝 Регистрация пользователя в PostgreSQL: name=%s city=%s", name, city)
        user = await pgdb.create_user(name=name, phone=phone, city=city, fish=fish)
        user_id = user["id"]

        if sheets_handler:
            sheet_result = sheets_handler.upsert_user(
                user_id=user_id,
                name=name,
                phone=phone,
                city=city,
                fish=fish,
                created_at=user.get("created_at"),
            )
        else:
            sheet_result = {"ok": False, "error": "disabled"}
        await pgdb.mark_user_sheet_sync(user_id, bool(sheet_result.get("ok")), sheet_result.get("error", ""))

        if data.telegram_chat_id:
            telegram_text = (
                f"✅ <b>Новый пользователь зарегистрирован</b>\n\n"
                f"<b>ID:</b> {user_id}\n"
                f"<b>Имя:</b> {name}\n"
                f"<b>Телефон:</b> {phone}\n"
                f"<b>Город:</b> {city}\n"
                f"<b>Рыба:</b> {fish}\n"
                f"<b>Время:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
            )
            await send_msg_via_bot(data.telegram_chat_id, telegram_text)

        if not sheet_result.get("ok"):
            logger.warning("Google Sheets sync failed during register_user: %s", sheet_result.get("error", "unknown_error"))

        return {
            "ok": True,
            "user_id": user_id,
            "sheets_synced": bool(sheet_result.get("ok")),
            "sheets_error": "" if sheet_result.get("ok") else "Google Sheets временно недоступен",
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("❌ Ошибка регистрации пользователя")
        raise HTTPException(status_code=500, detail="Внутренняя ошибка сервиса")

async def send_push_notification(fcm_token: str, title: str, body: str, data: Optional[Dict[str, str]] = None) -> bool:
    """Безопасная отправка push: если Firebase не настроен, сервис не падает."""
    token = (fcm_token or "").strip()
    if not token:
        return False
    if not FIREBASE_AVAILABLE or messaging is None:
        logger.info("Firebase не настроен: push не отправлен, но событие обработано безопасно")
        return False
    try:
        message = messaging.Message(
            notification=messaging.Notification(title=title, body=body),
            token=token,
            data=data or {},
        )
        messaging.send(message)
        return True
    except Exception as e:
        logger.error(f"❌ Ошибка отправки Firebase push: {e}")
        return False

class TestPushIn(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=100)
    region: str = Field(..., min_length=1, max_length=200)
    fish: Optional[str] = Field(None, max_length=200)

@app.post("/test_push", dependencies=[Depends(verify_api_key), Depends(rate_limit_test_push)])
async def test_push(data: TestPushIn):
    title = "🎣 Новый свежий пост"

    user_id = (data.user_id or "").strip()
    region_text = (data.region or "").strip()
    fish_text = (data.fish or "").strip()

    if not user_id:
        raise HTTPException(status_code=400, detail="user_id обязателен")

    if not region_text:
        raise HTTPException(status_code=400, detail="region обязателен")

    body = (
        f"{fish_text or 'Рыбалка'} • {region_text}\n"
        "Найден актуальный отчёт. Откройте FishFinder, чтобы посмотреть детали."
    )

    row = await pgdb.fetchrow(
        """
        SELECT fcm_token, notifications_enabled
        FROM push_settings
        WHERE user_id = $1
        """,
        user_id
    )

    if not row:
        return {
            "ok": False,
            "error": "Пользователь не найден"
        }

    fcm_token, enabled = row

    if not enabled:
        return {
            "ok": False,
            "error": "Уведомления выключены"
        }

    if not fcm_token:
        return {
            "ok": False,
            "error": "FCM token отсутствует"
        }

    sent = await send_push_notification(
        fcm_token=fcm_token,
        title=title,
        body=body,
        data={
            "screen": "result_or_search",
            "region": region_text,
            "fish": fish_text,
            "user_id": user_id
        }
    )

    return {
        "ok": sent,
        "title": title,
        "body": body
    }

@app.post("/update_push_settings", response_model=UpdatePushSettingsOut, dependencies=[Depends(verify_api_key), Depends(rate_limit_profile)])
async def update_push_settings(data: UpdatePushSettingsIn):
    try:
        user_id = _resolve_user_identifier(data.user_id, data.device_id)
        if not user_id:
            return UpdatePushSettingsOut(ok=False, error="user_id_or_device_id_required")

        fcm_token = (data.fcm_token or "").strip()
        await _ensure_user_exists_for_mobile_update(user_id=user_id)

        await pgdb.execute(
            """
            INSERT INTO push_settings (user_id, notifications_enabled, fcm_token, updated_at)
            VALUES ($1, $2, $3, NOW())
            ON CONFLICT (user_id) DO UPDATE SET
                notifications_enabled = EXCLUDED.notifications_enabled,
                fcm_token = EXCLUDED.fcm_token,
                updated_at = NOW()
            """,
            user_id, bool(data.notifications_enabled), fcm_token
        )
        logger.info(
            "Push settings updated: user_id=%s enabled=%s token=%s",
            user_id,
            bool(data.notifications_enabled),
            "set" if fcm_token else "empty"
        )
        return UpdatePushSettingsOut(ok=True, user_id=user_id)
    except Exception:
        logger.exception("Failed to update push settings")
        return UpdatePushSettingsOut(
            ok=False,
            user_id=user_id if "user_id" in locals() else "",
            error="failed_to_update_push_settings"
        )

@app.post("/update_push_settings/", response_model=UpdatePushSettingsOut, include_in_schema=False, dependencies=[Depends(verify_api_key), Depends(rate_limit_profile)])
async def update_push_settings_compat(data: UpdatePushSettingsIn):
    return await update_push_settings(data)

@app.post("/update_profile", response_model=UpdateProfileOut, dependencies=[Depends(verify_api_key), Depends(rate_limit_profile)])
async def update_profile(data: UpdateProfileIn):
    try:
        user_id = _resolve_user_identifier(data.user_id, data.device_id)
        name = (data.name or "").strip()
        city = (data.city or "").strip()
        fish = (data.fish or "").strip()

        if not user_id:
            return UpdateProfileOut(ok=False, error="user_id_or_device_id_required")
        if not name:
            return UpdateProfileOut(ok=False, user_id=user_id, error="name_required")
        if not city:
            return UpdateProfileOut(ok=False, user_id=user_id, error="city_required")

        city = _validate_city(city)
        await _ensure_user_exists_for_mobile_update(user_id=user_id, name=name, city=city, fish=fish)

        user = await pgdb.update_user(user_id=user_id, name=name, city=city, fish=fish)
        if not user:
            return UpdateProfileOut(ok=False, user_id=user_id, error="user_not_found")

        if sheets_handler:
            result = sheets_handler.upsert_user(
                user_id=user_id,
                name=name,
                phone=user.get("phone", ""),
                city=city,
                fish=fish,
                created_at=user.get("created_at"),
            )
        else:
            result = {"ok": False, "error": "disabled"}
        await pgdb.mark_user_sheet_sync(user_id, bool(result.get("ok")), result.get("error", ""))

        if not result.get("ok"):
            logger.warning("Google Sheets sync failed during update_profile: %s", result.get("error", "unknown_error"))

        return UpdateProfileOut(
            ok=True,
            user_id=user_id,
            error="" if result.get("ok") else "google_sheets_temporarily_unavailable"
        )
    except Exception:
        logger.exception("Failed to update profile")
        return UpdateProfileOut(
            ok=False,
            user_id=user_id if "user_id" in locals() else "",
            error="internal_service_error"
        )

@app.post("/update_profile/", response_model=UpdateProfileOut, include_in_schema=False, dependencies=[Depends(verify_api_key), Depends(rate_limit_profile)])
async def update_profile_compat(data: UpdateProfileIn):
    return await update_profile(data)

@app.on_event("shutdown")
async def shutdown():
    global _cleanup_task
    if _cleanup_task and not _cleanup_task.done():
        _cleanup_task.cancel()
        try:
            await _cleanup_task
        except asyncio.CancelledError:
            pass
    _cleanup_task = None
    await pgdb.close_pool()

@app.get("/health")
async def health_check():
    db_connected = False
    db_error = ""
    try:
        await pgdb.fetchval("SELECT 1")
        db_connected = True
    except Exception as exc:
        db_error = exc.__class__.__name__
        logger.warning("Health check DB probe failed: %s", db_error)

    firebase_credentials = os.getenv("FIREBASE_CREDENTIALS", "")
    health_payload = {
        "status": "healthy" if db_connected else "degraded",
        "service": "Fishing Info API",
        "version": SERVICE_VERSION,
        "timestamp": datetime.now().isoformat(),
        "checks": {
            "api": True,
            "database": db_connected,
            "google_sheets": sheets_handler.sheet is not None if sheets_handler else False,
            "firebase_sdk": FIREBASE_AVAILABLE,
        },
        "config": {
            "project_id": "set" if _is_configured(os.getenv("PROJECT_ID")) else "missing",
            "bot_token": "set" if _is_configured(BOT_TOKEN) else "missing",
            "database_url": "set" if _is_configured(os.getenv("DATABASE_URL") or os.getenv("POSTGRES_DSN")) else "missing",
            "sheets_credentials_file": "set" if os.path.exists(SERVICE_ACCOUNT_FILE) else "missing",
            "firebase_credentials_file": "set" if (_is_configured(firebase_credentials) and os.path.exists(firebase_credentials)) else "missing",
        },
    }
    if db_error:
        health_payload["checks"]["database_error"] = db_error
    return health_payload

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api_service:app",
        host=API_HOST,
        port=API_PORT,
        reload=True,
        log_level="info"
    )
