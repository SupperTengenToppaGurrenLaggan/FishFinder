import os
import asyncio
import logging
import re
from datetime import datetime
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, filters, ContextTypes
import post_parser
import location_parser
import db as pgdb

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
ALLOW_CHANNEL_TITLE_USERNAME_FALLBACK = os.getenv("ALLOW_CHANNEL_TITLE_USERNAME_FALLBACK", "true").strip().lower() in {"1", "true", "yes", "on"}

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger("fishing_bot")

FIREBASE_AVAILABLE = False
try:
    import firebase_admin
    from firebase_admin import credentials, messaging

    firebase_credentials_file = os.getenv("FIREBASE_CREDENTIALS", "")
    if firebase_credentials_file and os.path.exists(firebase_credentials_file):
        if not firebase_admin._apps:
            firebase_admin.initialize_app(credentials.Certificate(firebase_credentials_file))
        FIREBASE_AVAILABLE = True
    else:
        logger.info("Firebase Admin SDK не настроен: push-уведомления будут логироваться без падения")
except Exception as firebase_error:
    firebase_admin = None
    messaging = None
    logger.warning("Firebase Admin SDK unavailable: %s", firebase_error.__class__.__name__)

async def init_db():
    await pgdb.ensure_schema()
    logger.info("PostgreSQL база данных инициализирована")

def _post_is_fresh(published_ts: int, max_days: int = 7) -> bool:
    if not published_ts:
        return False
    return int(datetime.now().timestamp()) - int(published_ts) <= max_days * 24 * 60 * 60

def _safe_match(value: str, pattern: str) -> bool:
    # pattern может содержать несколько регионов/рыб пользователя.
    return post_parser.matches_region(value, pattern, value)

def _safe_fish_match(post_fish: str, user_fish: str, post_text: str = "") -> bool:
    # Совпадение по рыбе есть, если пересекается хотя бы одно значение.
    return post_parser.matches_fish(post_text or post_fish, user_fish, post_fish)

TELEGRAM_USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{5,32}$")

def _clean_text(value) -> str:
    return str(value or "").strip()

def _valid_telegram_username(value: str) -> bool:
    return bool(TELEGRAM_USERNAME_RE.fullmatch(_clean_text(value)))

def _first_attr(*objects, attr_name: str):
    for obj in objects:
        if obj is None:
            continue
        value = getattr(obj, attr_name, None)
        if value is not None:
            return value
    return None

def _chat_id(chat, message=None) -> int | None:
    candidates = [
        _first_attr(chat, attr_name="id"),
        _first_attr(message, attr_name="chat_id"),
        _first_attr(getattr(message, "chat", None), attr_name="id"),
        _first_attr(getattr(message, "sender_chat", None), attr_name="id"),
    ]
    for value in candidates:
        if value is None or value == "":
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return None

def _chat_username(chat, message=None, channel_title: str = "") -> str:
    candidates = [
        _first_attr(chat, attr_name="username"),
        _first_attr(getattr(message, "chat", None), attr_name="username"),
        _first_attr(getattr(message, "sender_chat", None), attr_name="username"),
        _first_attr(getattr(message, "forward_from_chat", None), attr_name="username"),
    ]
    for value in candidates:
        username = _clean_text(value).lstrip("@")
        if username:
            return username

    title = _clean_text(channel_title).lstrip("@")
    if ALLOW_CHANNEL_TITLE_USERNAME_FALLBACK and _valid_telegram_username(title):
        logger.info("chat_username пустой; используем безопасный fallback из channel_title: %s", title)
        return title

    return ""

def _chat_title(chat, message=None) -> str:
    candidates = [
        _first_attr(chat, attr_name="title"),
        _first_attr(getattr(message, "chat", None), attr_name="title"),
        _first_attr(getattr(message, "sender_chat", None), attr_name="title"),
        _first_attr(chat, attr_name="full_name"),
    ]
    for value in candidates:
        title = _clean_text(value)
        if title:
            return title
    return ""

def _source_channel_display(chat_username: str = "", channel_title: str = "") -> str:
    username = (chat_username or "").strip()
    if username:
        return f"@{username}"
    return (channel_title or "").strip() or "Неизвестный канал"

async def send_push_notification(fcm_token: str, title: str, body: str, data: dict | None = None) -> bool:
    """Отправка через Firebase Admin SDK. Если Firebase не настроен, логируем и не падаем."""
    token = (fcm_token or "").strip()
    if not token:
        return False
    if not FIREBASE_AVAILABLE or messaging is None:
        logger.info("Firebase не настроен: push не отправлен, но обработка нового поста продолжена")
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
        logger.error("Firebase push send failed: %s", e.__class__.__name__)
        return False

async def notify_matching_users(post: dict):
    """FCM-рассылка: регион должен совпасть, рыба — хотя бы одна из списка пользователя."""
    published_ts = int(post.get("published_ts") or 0)
    if not _post_is_fresh(published_ts):
        return

    post_region = (post.get("region_detected") or "").strip()
    post_fish = (post.get("fish_detected") or "").strip()
    post_region_id = post.get("region_id")
    post_fish_species_id = post.get("fish_species_id")
    post_text = (post.get("text") or "").strip()
    if not post_region and post_region_id is None:
        return

    users = await pgdb.fetch(
        """
        SELECT user_id, notifications_enabled, fcm_token, city, fish, region_id, fish_species_id
        FROM push_settings
        WHERE notifications_enabled = TRUE
        """
    )

    title = "🎣 Новый свежий пост"
    body = f"{post_fish or 'Рыбалка'} • {post_region}\nНайден актуальный отчёт. Откройте FishFinder, чтобы посмотреть детали."

    for user_id, enabled, fcm_token, user_city, user_fish, user_region_id, user_fish_species_id in users:
        if not enabled or not fcm_token:
            continue

        if user_region_id is not None and post_region_id is not None:
            region_match = int(user_region_id) == int(post_region_id)
        else:
            region_match = _safe_match(post_region, user_city)
        if not region_match:
            continue

        if user_fish_species_id is not None and post_fish_species_id is not None:
            fish_match = int(user_fish_species_id) == int(post_fish_species_id)
        elif (user_fish or "").strip():
            fish_match = _safe_fish_match(post_fish, user_fish, post_text)
        else:
            fish_match = True
        if not fish_match:
            continue

        await send_push_notification(
            fcm_token,
            title,
            body,
            {
                "screen": "result_or_search",
                "region": post_region,
                "fish": post_fish,
                "user_id": str(user_id),
            }
        )

async def save_post(chat_id, chat_username, channel_title, message_id, published_ts, text):
    """Сохраняет Telegram-пост в нормализованную PostgreSQL-схему."""

    if chat_id is None:
        raise ValueError("chat_id не найден в Telegram update")
    if message_id is None:
        raise ValueError("message_id не найден в Telegram update")

    chat_username = _clean_text(chat_username).lstrip("@")
    channel_title = _clean_text(channel_title)
    await pgdb.ensure_schema()

    published_at = datetime.fromtimestamp(published_ts)
    location_info = location_parser.extract_location(text)
    region_detected = (location_info.get("region_detected") or "").strip() or post_parser.extract_region_from_text(text)
    fish_detected = post_parser.extract_fish_from_text(text)
    location_raw = (location_info.get("location_raw") or "").strip()
    location_parts = [str(part or "").strip() for part in (location_info.get("location_parts") or []) if str(part or "").strip()]

    pool = await pgdb.get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            location_components = await pgdb.resolve_location_components(
                location_parts=location_parts,
                region_hint=region_detected,
                conn=conn,
            )
            region_id = location_components.get("region_id")
            region_detected = (location_components.get("region_detected") or region_detected or "").strip()
            fish_species_id = await pgdb.resolve_fish_species_id(fish_detected, conn=conn)
            location_region_name = str(location_components.get("location_region_name") or "")
            location_area_name = str(location_components.get("location_area_name") or "")
            location_place_name = str(location_components.get("location_place_name") or "")
            geocode_query = str(location_components.get("geocode_query") or "")
            location_normalized = str(location_components.get("location_normalized") or geocode_query or "")
            location_type = str(location_components.get("location_type") or (location_info.get("location_type") or "unknown"))
            map_location = await pgdb.resolve_map_location(
                location_raw=location_raw,
                location_normalized=location_normalized,
                location_type=location_type,
                region_id=region_id,
                geocode_query=geocode_query,
                location_area_name=location_area_name,
                location_place_name=location_place_name,
                allow_geocode=True,
                conn=conn,
            )
            latitude = map_location.get("latitude")
            longitude = map_location.get("longitude")
            map_location_id = map_location.get("map_location_id")
            location_confidence = str(map_location.get("confidence") or "unknown")
            telegram_channel_id = await pgdb.upsert_telegram_channel(
                chat_id=chat_id,
                username=chat_username,
                title=channel_title,
                conn=conn,
            )
            row = await conn.fetchrow(
                """
                INSERT INTO posts (
                    telegram_channel_id, message_id, published_at, text,
                    region_detected, fish_detected, region_id, fish_species_id,
                    location_raw, location_normalized, location_type,
                    location_region_name, location_area_name, location_place_name, geocode_query,
                    location_confidence, latitude, longitude, map_location_id
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18, $19)
                ON CONFLICT (telegram_channel_id, message_id) DO UPDATE SET
                    published_at = EXCLUDED.published_at,
                    text = EXCLUDED.text,
                    region_detected = EXCLUDED.region_detected,
                    fish_detected = EXCLUDED.fish_detected,
                    region_id = EXCLUDED.region_id,
                    fish_species_id = EXCLUDED.fish_species_id,
                    location_raw = EXCLUDED.location_raw,
                    location_normalized = EXCLUDED.location_normalized,
                    location_type = EXCLUDED.location_type,
                    location_region_name = EXCLUDED.location_region_name,
                    location_area_name = EXCLUDED.location_area_name,
                    location_place_name = EXCLUDED.location_place_name,
                    geocode_query = EXCLUDED.geocode_query,
                    location_confidence = EXCLUDED.location_confidence,
                    latitude = EXCLUDED.latitude,
                    longitude = EXCLUDED.longitude,
                    map_location_id = EXCLUDED.map_location_id
                RETURNING (xmax = 0) AS inserted
                """,
                telegram_channel_id,
                message_id,
                published_at,
                text,
                region_detected,
                fish_detected,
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
            )

    inserted = bool(row and row["inserted"])
    channel_display = _source_channel_display(chat_username, channel_title)
    if inserted:
        logger.info(f"Сохранён новый пост из {channel_display} ({message_id}), published_at={published_at.isoformat()}")
    else:
        logger.debug(f"Пост обновлён: {channel_display} ({message_id})")
    return {
        "inserted": inserted,
        "region_detected": region_detected,
        "fish_detected": fish_detected,
        "region_id": region_id,
        "fish_species_id": fish_species_id,
        "location_confidence": location_confidence,
        "map_location_id": map_location_id,
    }

async def on_channel_post(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        message = update.effective_message
        if not message:
            return

        text = message.text or message.caption or ""
        if not text.strip():
            logger.info("ℹ️ Пост без текста пропущен")
            return

        chat = update.effective_chat or getattr(message, "chat", None) or getattr(message, "sender_chat", None)
        channel_title = _chat_title(chat, message)
        chat_username = _chat_username(chat, message, channel_title)
        chat_id = _chat_id(chat, message)
        message_id = getattr(message, "message_id", None)
        channel_display = _source_channel_display(chat_username, channel_title)
        published_ts = int(message.date.timestamp())

        logger.info(
            "Telegram source resolved: chat_id=%s chat_username=%s channel_title=%s message_id=%s",
            chat_id,
            "set" if chat_username else "empty",
            channel_title or "empty",
            message_id,
        )

        saved_post = await save_post(
            chat_id,
            chat_username,
            channel_title,
            message_id,
            published_ts,
            text.strip()
        )
        saved = bool(saved_post.get("inserted"))

        if saved:

            await notify_matching_users({
                "chat_username": chat_username,
                "channel_title": channel_title,
                "message_id": message_id,
                "published_ts": published_ts,
                "text": text.strip(),
                "region_detected": saved_post.get("region_detected") or "",
                "fish_detected": saved_post.get("fish_detected") or "",
                "region_id": saved_post.get("region_id"),
                "fish_species_id": saved_post.get("fish_species_id"),
            })

    except Exception:
        logger.exception("Post processing failed")

async def run_bot():
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN не найден в .env")

    await init_db()

    application = (
        ApplicationBuilder()
        .token(BOT_TOKEN)
        .connect_timeout(30)
        .read_timeout(30)
        .write_timeout(30)
        .pool_timeout(30)
        .build()
    )

    application.add_handler(
        MessageHandler(filters.ChatType.CHANNEL & filters.ALL, on_channel_post)
    )

    logger.info("🚀 Бот запущен и слушает каналы...")
    logger.info("📊 Бот работает в автономном режиме, команды не обрабатываются")
    logger.info("💬 Все новые посты из каналов будут выводиться в консоль")

    await application.initialize()
    await application.start()
    await application.updater.start_polling(drop_pending_updates=True)

    try:
        while True:
            await asyncio.sleep(5)
    finally:
        await application.updater.stop()
        await application.stop()
        await application.shutdown()
        await pgdb.close_pool()

async def main():
    while True:
        try:
            await run_bot()
        except Exception:
            logger.exception("Bot crashed")
            logger.info("🔁 Повторный запуск через 10 секунд...")
            await asyncio.sleep(10)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("⏹️ Бот остановлен пользователем")
