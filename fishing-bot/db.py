import asyncio
import logging
import os
import re
import uuid
from typing import Any, Optional
from urllib.parse import urlparse

import asyncpg
from dotenv import load_dotenv
import location_parser
import map_geocoder

load_dotenv()
logger = logging.getLogger("postgres_db")

DATABASE_URL = os.getenv("DATABASE_URL") or os.getenv("POSTGRES_DSN")
PGHOST = os.getenv("PGHOST", "127.0.0.1")
PGPORT = int(os.getenv("PGPORT", "5432"))
PGDATABASE = os.getenv("PGDATABASE", "fishing_bot")
PGUSER = os.getenv("PGUSER", "postgres")
PGPASSWORD = os.getenv("PGPASSWORD", "postgres")

_pool: Optional[asyncpg.Pool] = None
_schema_ready = False
_schema_lock = asyncio.Lock()

REGION_DICTIONARY_SEED = [
    {
        "name": "Сахалинская область",
        "normalized_name": "сахалинская_область",
        "aliases": [
            "сахалин",
            "сахалинская область",
            "сахалинская обл",
            "южно-сахалинск",
            "южно сахалинск",
            "корсаков",
            "холмск",
            "анива",
            "охотское",
            "невельск",
        ],
        "latitude": 50.690984,
        "longitude": 142.950568,
        "default_zoom": 6,
    },
    {
        "name": "Приморский край",
        "normalized_name": "приморский_край",
        "aliases": [
            "приморье",
            "приморский край",
            "владивосток",
            "находка",
            "уссурийск",
            "артем",
            "артём",
            "русский остров",
            "залив петра великого",
            "тавричанка",
            "тавричанке",
            "тавричанки",
            "поселок тавричанка",
            "посёлок тавричанка",
            "п тавричанка",
            "п. тавричанка",
        ],
        "latitude": 45.052564,
        "longitude": 134.920872,
        "default_zoom": 6,
    },
    {
        "name": "Хабаровский край",
        "normalized_name": "хабаровский_край",
        "aliases": [
            "хабаровский край",
            "хабаровск",
            "комсомольск-на-амуре",
            "комсомольск на амуре",
            "амур",
            "амурский лиман",
        ],
        "latitude": 50.588843,
        "longitude": 135.0,
        "default_zoom": 5,
    },
    {
        "name": "Камчатский край",
        "normalized_name": "камчатский_край",
        "aliases": [
            "камчатка",
            "камчатский край",
            "петропавловск-камчатский",
            "петропавловск камчатский",
            "авачинская бухта",
        ],
        "latitude": 56.132739,
        "longitude": 159.531291,
        "default_zoom": 5,
    },
    {
        "name": "Магаданская область",
        "normalized_name": "магаданская_область",
        "aliases": [
            "магадан",
            "магаданская область",
            "магаданская обл",
            "охотское море",
        ],
        "latitude": 62.9,
        "longitude": 153.7,
        "default_zoom": 5,
    },
    {
        "name": "Чукотский автономный округ",
        "normalized_name": "чукотский_автономный_округ",
        "aliases": [
            "чукотка",
            "чукотский автономный округ",
            "анадырь",
        ],
        "latitude": 66.0,
        "longitude": 169.0,
        "default_zoom": 4,
    },
    {
        "name": "Республика Саха",
        "normalized_name": "республика_саха",
        "aliases": [
            "якутия",
            "республика саха",
            "саха",
            "якутск",
        ],
        "latitude": 66.761345,
        "longitude": 124.123753,
        "default_zoom": 4,
    },
]

FISH_SPECIES_DICTIONARY_SEED = [
    {"name": "Кунджа", "normalized_name": "кунджа", "aliases": ["кунджа", "кунджу", "кунджи"]},
    {"name": "Корюшка", "normalized_name": "корюшка", "aliases": ["корюшка", "корюха", "зубарь", "зубатка"]},
    {"name": "Камбала", "normalized_name": "камбала", "aliases": ["камбала", "камбалка", "камбалу"]},
    {"name": "Навага", "normalized_name": "навага", "aliases": ["навага", "наважка", "навагу"]},
    {"name": "Сима", "normalized_name": "сима", "aliases": ["сима", "симу"]},
    {"name": "Горбуша", "normalized_name": "горбуша", "aliases": ["горбуша", "горбушу", "горбыль"]},
    {"name": "Кета", "normalized_name": "кета", "aliases": ["кета", "кету"]},
    {"name": "Минтай", "normalized_name": "минтай", "aliases": ["минтай", "минтая"]},
    {"name": "Сельдь", "normalized_name": "сельдь", "aliases": ["сельдь", "селедка", "селёдка"]},
    {"name": "Терпуг", "normalized_name": "терпуг", "aliases": ["терпуг", "терпуга"]},
]

ALLOWED_MAP_LOCATION_TYPES = {
    "river",
    "lake",
    "bay",
    "city",
    "area",
    "island",
    "cape",
    "channel",
    "reservoir",
    "sea",
    "district",
    "settlement",
    "unknown",
}

ALLOWED_MAP_CONFIDENCE = {"exact", "approximate", "unknown"}
ALLOWED_POST_LOCATION_CONFIDENCE = {"exact", "approximate", "region_center", "unknown", ""}
ALLOWED_MAP_LOCATION_CANDIDATE_STATUS = {"pending", "auto_approved", "approved", "rejected"}

MAP_LOCATIONS_SEED = [
    {
        "region_normalized_name": "сахалинская_область",
        "name": "озеро Буссе",
        "normalized_name": "озеро_буссе",
        "location_type": "lake",
        "aliases": ["оз буссе", "оз. буссе", "буссе"],
        "latitude": 46.43,
        "longitude": 143.33,
        "confidence": "approximate",
        "source": "manual",
    },
    {
        "region_normalized_name": "сахалинская_область",
        "name": "залив Анива",
        "normalized_name": "залив_анива",
        "location_type": "bay",
        "aliases": ["анива", "зал анива", "зал. анива"],
        "latitude": 46.54,
        "longitude": 142.62,
        "confidence": "approximate",
        "source": "manual",
    },
    {
        "region_normalized_name": "приморский_край",
        "name": "бухта Новик",
        "normalized_name": "бухта_новик",
        "location_type": "bay",
        "aliases": ["новик", "бухта новик"],
        "latitude": 43.03,
        "longitude": 131.86,
        "confidence": "approximate",
        "source": "manual",
    },
]

def _connect_kwargs() -> dict[str, Any]:
    if DATABASE_URL:
        return {"dsn": DATABASE_URL}
    return {
        "host": PGHOST,
        "port": PGPORT,
        "database": PGDATABASE,
        "user": PGUSER,
        "password": PGPASSWORD,
    }

def _connection_label() -> str:
    if DATABASE_URL:
        try:
            parsed = urlparse(DATABASE_URL)
            host = parsed.hostname or "unknown"
            port = parsed.port or 5432
            db_name = (parsed.path or "").lstrip("/") or "unknown"
            return f"{host}:{port}/{db_name}"
        except Exception:
            return "DATABASE_URL"
    return f"{PGHOST}:{PGPORT}/{PGDATABASE}"

def _sql_label(sql: str) -> str:
    compact = " ".join((sql or "").strip().split())
    if len(compact) > 80:
        return compact[:77] + "..."
    return compact or "<empty-sql>"

async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        try:
            _pool = await asyncpg.create_pool(
                **_connect_kwargs(),
                min_size=int(os.getenv("POSTGRES_POOL_MIN", "1")),
                max_size=int(os.getenv("POSTGRES_POOL_MAX", "10")),
                command_timeout=float(os.getenv("POSTGRES_COMMAND_TIMEOUT", "30")),
            )
            logger.info("PostgreSQL pool created: %s", _connection_label())
        except Exception:
            logger.exception("Failed to create PostgreSQL pool: %s", _connection_label())
            raise
    return _pool

async def close_pool() -> None:
    global _pool, _schema_ready
    if _pool is not None:
        await _pool.close()
        _pool = None
        _schema_ready = False

async def execute(sql: str, *args: Any) -> str:
    pool = await get_pool()
    try:
        async with pool.acquire() as conn:
            return await conn.execute(sql, *args)
    except Exception:
        logger.exception("PostgreSQL execute failed: %s", _sql_label(sql))
        raise

async def fetch(sql: str, *args: Any) -> list[asyncpg.Record]:
    pool = await get_pool()
    try:
        async with pool.acquire() as conn:
            return await conn.fetch(sql, *args)
    except Exception:
        logger.exception("PostgreSQL fetch failed: %s", _sql_label(sql))
        raise

async def fetchrow(sql: str, *args: Any) -> Optional[asyncpg.Record]:
    pool = await get_pool()
    try:
        async with pool.acquire() as conn:
            return await conn.fetchrow(sql, *args)
    except Exception:
        logger.exception("PostgreSQL fetchrow failed: %s", _sql_label(sql))
        raise

async def fetchval(sql: str, *args: Any) -> Any:
    pool = await get_pool()
    try:
        async with pool.acquire() as conn:
            return await conn.fetchval(sql, *args)
    except Exception:
        logger.exception("PostgreSQL fetchval failed: %s", _sql_label(sql))
        raise

async def _has_column(conn: asyncpg.Connection, table: str, column: str) -> bool:
    return bool(await conn.fetchval(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = $1 AND column_name = $2
        """,
        table, column
    ))

async def _has_fk(conn: asyncpg.Connection, table: str, ref_table: str, columns: list[str]) -> bool:
    return bool(await conn.fetchval(
        """
        SELECT 1
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        JOIN pg_class rt ON rt.oid = c.confrelid
        WHERE n.nspname = 'public'
          AND t.relname = $1
          AND c.contype = 'f'
          AND rt.relname = $2
          AND ARRAY(
              SELECT a.attname::text
              FROM unnest(c.conkey) WITH ORDINALITY AS cols(attnum, ord)
              JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = cols.attnum
              ORDER BY cols.ord
          )::text[] = $3::text[]
        """,
        table,
        ref_table,
        columns,
    ))

async def _has_unique_constraint(conn: asyncpg.Connection, table: str, columns: list[str]) -> bool:
    return bool(await conn.fetchval(
        """
        SELECT 1
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        WHERE n.nspname = 'public'
          AND t.relname = $1
          AND c.contype = 'u'
          AND ARRAY(
              SELECT a.attname::text
              FROM unnest(c.conkey) WITH ORDINALITY AS cols(attnum, ord)
              JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = cols.attnum
              ORDER BY cols.ord
          )::text[] = $2::text[]
        """,
        table,
        columns,
    ))

async def _drop_unique_constraints_by_columns(conn: asyncpg.Connection, table: str, columns: list[str]) -> None:
    rows = await conn.fetch(
        """
        SELECT c.conname
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        WHERE n.nspname = 'public'
          AND t.relname = $1
          AND c.contype = 'u'
          AND ARRAY(
              SELECT a.attname::text
              FROM unnest(c.conkey) WITH ORDINALITY AS cols(attnum, ord)
              JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = cols.attnum
              ORDER BY cols.ord
          )::text[] = $2::text[]
        """,
        table,
        columns,
    )
    for row in rows:
        conname = row["conname"]
        await conn.execute(f'ALTER TABLE "{table}" DROP CONSTRAINT IF EXISTS "{conname}"')

async def _has_constraint_name(conn: asyncpg.Connection, table: str, constraint_name: str) -> bool:
    return bool(await conn.fetchval(
        """
        SELECT 1
        FROM pg_constraint c
        JOIN pg_class t ON t.oid = c.conrelid
        JOIN pg_namespace n ON n.oid = t.relnamespace
        WHERE n.nspname = 'public'
          AND t.relname = $1
          AND c.conname = $2
        """,
        table,
        constraint_name,
    ))

def normalize_lookup_value(value: str) -> str:
    normalized = (value or "").casefold().replace("ё", "е")
    normalized = re.sub(r"[‐‑‒–—−]", "-", normalized)
    normalized = re.sub(r"[\u00a0\t\n\r]+", " ", normalized)
    normalized = normalized.strip(" \t.,;:!?()[]{}\"'`“”«»")
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip()

def _normalize_lookup_key(value: str) -> str:
    return normalize_lookup_value(value).replace(" ", "_")

def _split_lookup_candidates(value: str) -> list[str]:
    source = (value or "").strip()
    if not source:
        return []
    candidates: list[str] = []

    def _add(raw: str) -> None:
        normalized = normalize_lookup_value(raw)
        if normalized and normalized not in candidates:
            candidates.append(normalized)

    _add(source)
    for chunk in re.split(r"[,;/|]+|\s+и\s+|\s+или\s+", source, flags=re.IGNORECASE):
        _add(chunk)
    return candidates

def _prepare_aliases(values: list[str]) -> list[str]:
    aliases: list[str] = []
    for value in values:
        normalized = normalize_lookup_value(value)
        if normalized and normalized not in aliases:
            aliases.append(normalized)
    return aliases

async def _seed_dictionary_rows(
    conn: asyncpg.Connection,
    table_name: str,
    rows: list[dict[str, Any]],
) -> None:
    if table_name not in {"regions", "fish_species"}:
        raise ValueError(f"Unsupported dictionary table: {table_name}")

    for row in rows:
        name = str(row.get("name") or "").strip()
        if not name:
            continue
        normalized_name = _normalize_lookup_key(str(row.get("normalized_name") or name))
        aliases = _prepare_aliases([name, normalized_name, *list(row.get("aliases") or [])])
        if table_name == "regions":
            latitude = row.get("latitude")
            longitude = row.get("longitude")
            default_zoom = row.get("default_zoom", 7)
            await conn.execute(
                """
                INSERT INTO regions (name, normalized_name, aliases, latitude, longitude, default_zoom)
                VALUES ($1, $2, $3::text[], $4, $5, $6)
                ON CONFLICT (normalized_name)
                DO UPDATE SET
                    name = EXCLUDED.name,
                    aliases = (
                        SELECT ARRAY(
                            SELECT DISTINCT alias
                            FROM unnest(COALESCE(regions.aliases, '{}'::text[]) || COALESCE(EXCLUDED.aliases, '{}'::text[])) AS alias
                            WHERE alias IS NOT NULL AND alias <> ''
                        )
                    ),
                    latitude = COALESCE(EXCLUDED.latitude, regions.latitude),
                    longitude = COALESCE(EXCLUDED.longitude, regions.longitude),
                    default_zoom = COALESCE(EXCLUDED.default_zoom, regions.default_zoom),
                    updated_at = NOW()
                """,
                name,
                normalized_name,
                aliases,
                latitude,
                longitude,
                default_zoom,
            )
        else:
            await conn.execute(
                """
                INSERT INTO fish_species (name, normalized_name, aliases)
                VALUES ($1, $2, $3::text[])
                ON CONFLICT (normalized_name)
                DO UPDATE SET
                    name = EXCLUDED.name,
                    aliases = (
                        SELECT ARRAY(
                            SELECT DISTINCT alias
                            FROM unnest(COALESCE(fish_species.aliases, '{}'::text[]) || COALESCE(EXCLUDED.aliases, '{}'::text[])) AS alias
                            WHERE alias IS NOT NULL AND alias <> ''
                        )
                    ),
                    updated_at = NOW()
                """,
                name,
                normalized_name,
                aliases,
            )

async def _resolve_dictionary_id(
    table_name: str,
    value: str,
    conn: Optional[asyncpg.Connection] = None,
) -> Optional[int]:
    if table_name not in {"regions", "fish_species"}:
        raise ValueError(f"Unsupported dictionary table: {table_name}")

    candidates = _split_lookup_candidates(value)
    if not candidates:
        return None

    async def _run(local_conn: asyncpg.Connection) -> Optional[int]:
        for candidate in candidates:
            candidate_key = candidate.replace(" ", "_")
            row = await local_conn.fetchrow(
                f"SELECT id FROM {table_name} WHERE normalized_name = $1",
                candidate_key,
            )
            if row:
                return int(row["id"])

        rows = await local_conn.fetch(f"SELECT id, name, normalized_name, aliases FROM {table_name}")
        for row in rows:
            options = {
                normalize_lookup_value(str(row["name"] or "")),
                normalize_lookup_value(str(row["normalized_name"] or "").replace("_", " ")),
            }
            for alias in row["aliases"] or []:
                options.add(normalize_lookup_value(str(alias or "")))
            options.discard("")
            if any(candidate in options for candidate in candidates):
                return int(row["id"])
        return None

    if conn is not None:
        return await _run(conn)

    await ensure_schema()
    pool = await get_pool()
    async with pool.acquire() as local_conn:
        return await _run(local_conn)

async def resolve_region_id(value: str, conn: Optional[asyncpg.Connection] = None) -> Optional[int]:
    return await _resolve_dictionary_id("regions", value, conn=conn)

async def resolve_fish_species_id(value: str, conn: Optional[asyncpg.Connection] = None) -> Optional[int]:
    return await _resolve_dictionary_id("fish_species", value, conn=conn)

async def _region_row_by_id(region_id: Optional[int], conn: asyncpg.Connection) -> Optional[asyncpg.Record]:
    if region_id is None:
        return None
    return await conn.fetchrow(
        "SELECT id, name, normalized_name FROM regions WHERE id = $1",
        int(region_id),
    )

def _compose_geocode_query(place_name: str, area_name: str, region_name: str) -> str:
    values: list[str] = []
    place = (place_name or "").strip()
    area = (area_name or "").strip()
    region = (region_name or "").strip()
    if place:
        values.append(place)
    if area and normalize_lookup_value(area) != normalize_lookup_value(place):
        values.append(area)
    if region:
        values.append(region)
    values.append("Россия")
    return ", ".join([item for item in values if item])

async def resolve_location_components(
    location_parts: list[str],
    region_hint: str = "",
    conn: Optional[asyncpg.Connection] = None,
) -> dict[str, Any]:
    clean_parts = []
    for part in location_parts:
        normalized = location_parser.normalize_location_part(str(part or "").strip())
        normalized = str(normalized or "").strip()
        if normalized:
            clean_parts.append(normalized)

    specific_place_types = {"cape", "island", "bay", "lake", "river", "sea", "channel", "reservoir"}
    area_preferred_types = {"settlement", "city"}

    async def _run(local_conn: asyncpg.Connection) -> dict[str, Any]:
        explicit_region_idx = -1
        resolved_region_id: Optional[int] = None
        inferred_region_id: Optional[int] = None

        for idx, part in enumerate(clean_parts):
            region_id = await resolve_region_id(part, conn=local_conn)
            if region_id is not None:
                part_type = location_parser.detect_location_type_from_part(part)
                if part_type == "area":
                    explicit_region_idx = idx
                    resolved_region_id = int(region_id)
                    break
                if len(clean_parts) >= 2 and idx == len(clean_parts) - 1:
                    explicit_region_idx = idx
                    resolved_region_id = int(region_id)
                    break
                if inferred_region_id is None:
                    inferred_region_id = int(region_id)

        if resolved_region_id is None and inferred_region_id is not None:
            resolved_region_id = inferred_region_id

        if resolved_region_id is None and region_hint:
            region_id = await resolve_region_id(region_hint, conn=local_conn)
            if region_id is not None:
                resolved_region_id = int(region_id)

        region_name = ""
        if resolved_region_id is not None:
            region_row = await _region_row_by_id(resolved_region_id, local_conn)
            if region_row:
                region_name = str(region_row["name"] or "")

        non_region_parts = []
        for idx, part in enumerate(clean_parts):
            if idx == explicit_region_idx:
                continue
            non_region_parts.append(part)

        normalized_hint = normalize_lookup_value(region_hint)
        normalized_region_name = normalize_lookup_value(region_name)
        if explicit_region_idx < 0 and resolved_region_id is not None:
            filtered_non_region_parts = []
            for part in non_region_parts:
                part_norm = normalize_lookup_value(part)
                if part_norm and (part_norm == normalized_region_name or part_norm == normalized_hint):
                    continue
                filtered_non_region_parts.append(part)
            if filtered_non_region_parts:
                non_region_parts = filtered_non_region_parts

        typed_parts: list[tuple[str, str]] = []
        for part in non_region_parts:
            typed_parts.append((part, location_parser.detect_location_type_from_part(part)))

        area_name = ""
        place_name = ""
        if typed_parts:
            if len(typed_parts) == 1:
                single, single_type = typed_parts[0]
                if single_type == "area":
                    area_name = ""
                    place_name = ""
                elif resolved_region_id is not None:
                    if single_type in specific_place_types or explicit_region_idx >= 0:
                        place_name = single
                    else:
                        area_name = single
                else:
                    place_name = single
            else:
                area_idx: Optional[int] = None
                place_idx: Optional[int] = None

                for idx, (_, part_type) in enumerate(typed_parts):
                    if part_type in area_preferred_types:
                        area_idx = idx
                        break

                for idx in range(len(typed_parts) - 1, -1, -1):
                    part_type = typed_parts[idx][1]
                    if part_type in specific_place_types:
                        place_idx = idx
                        break

                if place_idx is None:
                    for idx in range(len(typed_parts) - 1, -1, -1):
                        if idx != area_idx:
                            place_idx = idx
                            break

                if area_idx is None:
                    for idx in range(len(typed_parts)):
                        if idx != place_idx:
                            area_idx = idx
                            break

                if area_idx is not None:
                    area_name = typed_parts[area_idx][0]
                if place_idx is not None:
                    place_name = typed_parts[place_idx][0]

                if area_name and place_name and normalize_lookup_value(area_name) == normalize_lookup_value(place_name):
                    area_name = ""

        location_type_source = place_name or area_name or region_name or (clean_parts[-1] if clean_parts else "")
        location_type = location_parser.detect_location_type_from_part(location_type_source)
        if location_type == "unknown" and area_name and not place_name:
            location_type = "settlement"
        if location_type == "unknown" and region_name and not area_name and not place_name:
            location_type = "area"

        geocode_query = _compose_geocode_query(place_name, area_name, region_name)
        region_detected = region_name
        if not region_detected and region_hint:
            region_detected = region_hint

        return {
            "region_id": resolved_region_id,
            "region_detected": region_detected,
            "location_region_name": region_name,
            "location_area_name": area_name,
            "location_place_name": place_name,
            "location_type": location_type,
            "geocode_query": geocode_query,
            "location_normalized": geocode_query,
        }

    if conn is not None:
        return await _run(conn)

    await ensure_schema()
    pool = await get_pool()
    async with pool.acquire() as local_conn:
        return await _run(local_conn)

def _location_lookup_candidates(location_raw: str, location_normalized: str) -> tuple[list[str], list[str]]:
    parts: list[str] = []
    raw = (location_raw or "").strip()
    normalized = (location_normalized or "").strip()
    if raw:
        parts.append(raw)
    if normalized:
        parts.append(normalized)
        parts.append(normalized.split(",", 1)[0].strip())

    alias_candidates: list[str] = []
    normalized_candidates: list[str] = []
    for part in parts:
        for candidate in _split_lookup_candidates(part):
            if candidate and candidate not in alias_candidates:
                alias_candidates.append(candidate)
            key = _normalize_lookup_key(candidate)
            if key and key not in normalized_candidates:
                normalized_candidates.append(key)

    return normalized_candidates, alias_candidates

def _build_map_location_aliases(location_raw: str, location_normalized: str, normalized_name: str) -> list[str]:
    values: list[str] = []
    raw = (location_raw or "").strip()
    normalized = (location_normalized or "").strip()
    if raw:
        values.append(raw)
        values.append(raw.replace(".", " "))
        values.append(raw.replace("-", " "))
    if normalized:
        values.append(normalized)
        values.append(normalized.split(",", 1)[0].strip())
        values.append(normalized.replace(",", " "))
    if normalized_name:
        values.append(normalized_name.replace("_", " "))
    return _prepare_aliases(values)

async def _upsert_map_location_candidate(
    conn: asyncpg.Connection,
    *,
    region_id: Optional[int],
    location_raw: str,
    location_normalized: str,
    normalized_name: str,
    location_type: str,
    latitude: Optional[float],
    longitude: Optional[float],
    confidence: str,
    source: str,
    geocoder_display_name: str,
    geocoder_class: str,
    geocoder_type: str,
    post_id: Optional[int],
    status: str,
) -> None:
    candidate_confidence = normalize_lookup_value(confidence or "unknown")
    if candidate_confidence not in ALLOWED_POST_LOCATION_CONFIDENCE:
        candidate_confidence = "unknown"
    candidate_status = normalize_lookup_value(status or "pending")
    if candidate_status not in ALLOWED_MAP_LOCATION_CANDIDATE_STATUS:
        candidate_status = "pending"

    await conn.execute(
        """
        INSERT INTO map_location_candidates (
            region_id,
            location_raw,
            location_normalized,
            normalized_name,
            location_type,
            latitude,
            longitude,
            confidence,
            source,
            geocoder_display_name,
            geocoder_class,
            geocoder_type,
            post_id,
            status
        )
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
        ON CONFLICT (region_id, normalized_name, location_type)
        DO UPDATE SET
            location_raw = CASE
                WHEN EXCLUDED.location_raw <> '' THEN EXCLUDED.location_raw
                ELSE map_location_candidates.location_raw
            END,
            location_normalized = EXCLUDED.location_normalized,
            latitude = COALESCE(EXCLUDED.latitude, map_location_candidates.latitude),
            longitude = COALESCE(EXCLUDED.longitude, map_location_candidates.longitude),
            confidence = EXCLUDED.confidence,
            source = CASE
                WHEN EXCLUDED.source <> '' THEN EXCLUDED.source
                ELSE map_location_candidates.source
            END,
            geocoder_display_name = CASE
                WHEN EXCLUDED.geocoder_display_name <> '' THEN EXCLUDED.geocoder_display_name
                ELSE map_location_candidates.geocoder_display_name
            END,
            geocoder_class = CASE
                WHEN EXCLUDED.geocoder_class <> '' THEN EXCLUDED.geocoder_class
                ELSE map_location_candidates.geocoder_class
            END,
            geocoder_type = CASE
                WHEN EXCLUDED.geocoder_type <> '' THEN EXCLUDED.geocoder_type
                ELSE map_location_candidates.geocoder_type
            END,
            post_id = COALESCE(EXCLUDED.post_id, map_location_candidates.post_id),
            status = EXCLUDED.status,
            updated_at = NOW()
        """,
        int(region_id) if region_id is not None else None,
        str(location_raw or ""),
        str(location_normalized or ""),
        str(normalized_name or ""),
        str(location_type or "unknown"),
        latitude,
        longitude,
        candidate_confidence,
        str(source or ""),
        str(geocoder_display_name or ""),
        str(geocoder_class or ""),
        str(geocoder_type or ""),
        int(post_id) if post_id is not None else None,
        candidate_status,
    )

async def _region_context_name(conn: asyncpg.Connection, region_id: Optional[int]) -> str:
    if region_id is None:
        return ""
    row = await conn.fetchrow("SELECT name FROM regions WHERE id = $1", int(region_id))
    if not row:
        return ""
    return str(row["name"] or "")

async def _seed_map_locations(conn: asyncpg.Connection) -> None:
    for row in MAP_LOCATIONS_SEED:
        region_id = await conn.fetchval(
            "SELECT id FROM regions WHERE normalized_name = $1",
            _normalize_lookup_key(str(row.get("region_normalized_name") or "")),
        )
        if region_id is None:
            continue

        name = str(row.get("name") or "").strip()
        normalized_name = _normalize_lookup_key(str(row.get("normalized_name") or name))
        location_type = normalize_lookup_value(str(row.get("location_type") or "unknown"))
        if location_type not in ALLOWED_MAP_LOCATION_TYPES:
            location_type = "unknown"
        confidence = normalize_lookup_value(str(row.get("confidence") or "approximate"))
        if confidence not in ALLOWED_MAP_CONFIDENCE:
            confidence = "unknown"
        aliases = _prepare_aliases([name, *list(row.get("aliases") or [])])

        await conn.execute(
            """
            INSERT INTO map_locations (
                region_id, name, normalized_name, location_type, aliases,
                latitude, longitude, confidence, source
            )
            VALUES ($1, $2, $3, $4, $5::text[], $6, $7, $8, $9)
            ON CONFLICT (region_id, normalized_name, location_type)
            DO UPDATE SET
                name = EXCLUDED.name,
                aliases = (
                    SELECT ARRAY(
                        SELECT DISTINCT alias
                        FROM unnest(COALESCE(map_locations.aliases, '{}'::text[]) || COALESCE(EXCLUDED.aliases, '{}'::text[])) AS alias
                        WHERE alias IS NOT NULL AND alias <> ''
                    )
                ),
                latitude = EXCLUDED.latitude,
                longitude = EXCLUDED.longitude,
                confidence = CASE
                    WHEN map_locations.confidence = 'exact' AND EXCLUDED.confidence <> 'exact' THEN map_locations.confidence
                    ELSE EXCLUDED.confidence
                END,
                source = CASE
                    WHEN map_locations.confidence = 'exact' AND EXCLUDED.confidence <> 'exact' THEN map_locations.source
                    ELSE EXCLUDED.source
                END,
                updated_at = NOW()
            """,
            int(region_id),
            name,
            normalized_name,
            location_type,
            aliases,
            float(row["latitude"]),
            float(row["longitude"]),
            confidence,
            str(row.get("source") or "manual"),
        )

async def resolve_map_location(
    location_raw: str,
    location_normalized: str,
    location_type: str,
    region_id: Optional[int],
    geocode_query: str = "",
    location_area_name: str = "",
    location_place_name: str = "",
    post_id: Optional[int] = None,
    allow_geocode: bool = True,
    conn: Optional[asyncpg.Connection] = None,
) -> dict[str, Any]:
    normalized_type = normalize_lookup_value(location_type or "unknown")
    if normalized_type not in ALLOWED_MAP_LOCATION_TYPES:
        normalized_type = "unknown"

    raw_value = str(location_raw or "").strip()
    normalized_value = str(location_normalized or "").strip()
    geocode_value = str(geocode_query or "").strip()
    area_value = str(location_area_name or "").strip()
    place_value = str(location_place_name or "").strip()
    if not normalized_value and geocode_value:
        normalized_value = geocode_value
    if not normalized_value and raw_value:
        normalized_value = raw_value

    normalized_candidates, alias_candidates = _location_lookup_candidates(location_raw, location_normalized)
    if geocode_value:
        geocode_candidates, geocode_aliases = _location_lookup_candidates(geocode_value, geocode_value)
        for candidate in geocode_candidates:
            if candidate not in normalized_candidates:
                normalized_candidates.insert(0, candidate)
        for alias in geocode_aliases:
            if alias not in alias_candidates:
                alias_candidates.insert(0, alias)

    primary_normalized_name = normalized_candidates[0] if normalized_candidates else ""

    async def _run(local_conn: asyncpg.Connection) -> dict[str, Any]:
        for normalized_name in normalized_candidates:
            if region_id is not None:
                row = await local_conn.fetchrow(
                    """
                    SELECT id, latitude, longitude, confidence
                    FROM map_locations
                    WHERE region_id = $1
                      AND normalized_name = $2
                      AND location_type = $3
                    LIMIT 1
                    """,
                    int(region_id),
                    normalized_name,
                    normalized_type,
                )
                if row:
                    return {
                        "latitude": row["latitude"],
                        "longitude": row["longitude"],
                        "confidence": row["confidence"],
                        "map_location_id": int(row["id"]),
                    }

            row = await local_conn.fetchrow(
                """
                SELECT id, latitude, longitude, confidence
                FROM map_locations
                WHERE normalized_name = $1
                  AND location_type = $2
                LIMIT 1
                """,
                normalized_name,
                normalized_type,
            )
            if row:
                return {
                    "latitude": row["latitude"],
                    "longitude": row["longitude"],
                    "confidence": row["confidence"],
                    "map_location_id": int(row["id"]),
                }

        for alias_name in alias_candidates:
            if region_id is not None:
                row = await local_conn.fetchrow(
                    """
                    SELECT id, latitude, longitude, confidence
                    FROM map_locations
                    WHERE region_id = $1
                      AND location_type = $2
                      AND $3 = ANY(aliases)
                    LIMIT 1
                    """,
                    int(region_id),
                    normalized_type,
                    alias_name,
                )
                if row:
                    return {
                        "latitude": row["latitude"],
                        "longitude": row["longitude"],
                        "confidence": row["confidence"],
                        "map_location_id": int(row["id"]),
                    }

            row = await local_conn.fetchrow(
                """
                SELECT id, latitude, longitude, confidence
                FROM map_locations
                WHERE location_type = $1
                  AND $2 = ANY(aliases)
                LIMIT 1
                """,
                normalized_type,
                alias_name,
            )
            if row:
                return {
                    "latitude": row["latitude"],
                    "longitude": row["longitude"],
                    "confidence": row["confidence"],
                    "map_location_id": int(row["id"]),
                }

        if normalized_type == "area" and region_id is not None:
            region_row = await local_conn.fetchrow(
                "SELECT latitude, longitude FROM regions WHERE id = $1",
                int(region_id),
            )
            if region_row and region_row["latitude"] is not None and region_row["longitude"] is not None:
                return {
                    "latitude": region_row["latitude"],
                    "longitude": region_row["longitude"],
                    "confidence": "region_center",
                    "map_location_id": None,
                }

        if not allow_geocode:
            if primary_normalized_name:
                await _upsert_map_location_candidate(
                    local_conn,
                    region_id=region_id,
                    location_raw=raw_value,
                    location_normalized=normalized_value,
                    normalized_name=primary_normalized_name,
                    location_type=normalized_type,
                    latitude=None,
                    longitude=None,
                    confidence="unknown",
                    source="db_lookup_only",
                    geocoder_display_name="",
                    geocoder_class="",
                    geocoder_type="",
                    post_id=post_id,
                    status="pending",
                )
            return {
                "latitude": None,
                "longitude": None,
                "confidence": "unknown",
                "map_location_id": None,
                "source": "none",
            }

        query = geocode_value or normalized_value or raw_value
        if query:
            expected_region = await _region_context_name(local_conn, region_id)
            geocode = await map_geocoder.geocode_location_query(
                location_normalized=query,
                expected_region=expected_region,
                location_type=normalized_type,
                conn=local_conn,
            )
            geocode_confidence = normalize_lookup_value(str(geocode.get("confidence") or "unknown"))
            if geocode_confidence not in ALLOWED_MAP_CONFIDENCE:
                geocode_confidence = "unknown"

            latitude = geocode.get("latitude")
            longitude = geocode.get("longitude")
            if (
                geocode_confidence in {"exact", "approximate"}
                and latitude is not None
                and longitude is not None
                and primary_normalized_name
            ):
                map_name = ", ".join([item for item in [place_value, area_value] if item]) or query.replace(", Россия", "").strip()
                aliases = _build_map_location_aliases(raw_value, query, primary_normalized_name)
                for alias in [place_value, area_value, f"{area_value} {place_value}".strip(), f"{place_value} {area_value}".strip()]:
                    if alias:
                        aliases = _prepare_aliases(aliases + [alias])
                map_row = await local_conn.fetchrow(
                    """
                    INSERT INTO map_locations (
                        region_id,
                        name,
                        normalized_name,
                        location_type,
                        aliases,
                        latitude,
                        longitude,
                        confidence,
                        source,
                        updated_at
                    )
                    VALUES ($1, $2, $3, $4, $5::text[], $6, $7, $8, $9, NOW())
                    ON CONFLICT (region_id, normalized_name, location_type)
                    DO UPDATE SET
                        name = EXCLUDED.name,
                        aliases = (
                            SELECT ARRAY(
                                SELECT DISTINCT alias
                                FROM unnest(COALESCE(map_locations.aliases, '{}'::text[]) || COALESCE(EXCLUDED.aliases, '{}'::text[])) AS alias
                                WHERE alias IS NOT NULL AND alias <> ''
                            )
                        ),
                        latitude = EXCLUDED.latitude,
                        longitude = EXCLUDED.longitude,
                        confidence = EXCLUDED.confidence,
                        source = EXCLUDED.source,
                        updated_at = NOW()
                    RETURNING id, latitude, longitude, confidence
                    """,
                    int(region_id) if region_id is not None else None,
                    map_name,
                    primary_normalized_name,
                    normalized_type,
                    aliases,
                    latitude,
                    longitude,
                    geocode_confidence,
                    "osm_auto",
                )
                return {
                    "latitude": map_row["latitude"],
                    "longitude": map_row["longitude"],
                    "confidence": map_row["confidence"],
                    "map_location_id": int(map_row["id"]),
                    "source": "osm_auto",
                }

            if primary_normalized_name:
                await _upsert_map_location_candidate(
                    local_conn,
                    region_id=region_id,
                    location_raw=raw_value,
                    location_normalized=query,
                    normalized_name=primary_normalized_name,
                    location_type=normalized_type,
                    latitude=latitude if geocode_confidence in {"exact", "approximate"} else None,
                    longitude=longitude if geocode_confidence in {"exact", "approximate"} else None,
                    confidence=geocode_confidence,
                    source="osm_auto_candidate",
                    geocoder_display_name=str(geocode.get("display_name") or ""),
                    geocoder_class=str(geocode.get("geocoder_class") or ""),
                    geocoder_type=str(geocode.get("geocoder_type") or ""),
                    post_id=post_id,
                    status="pending",
                )
            elif primary_normalized_name:
                await _upsert_map_location_candidate(
                    local_conn,
                    region_id=region_id,
                    location_raw=raw_value,
                    location_normalized=query,
                    normalized_name=primary_normalized_name,
                    location_type=normalized_type,
                    latitude=None,
                    longitude=None,
                    confidence="unknown",
                    source="nominatim_miss",
                    geocoder_display_name="",
                    geocoder_class="",
                    geocoder_type="",
                    post_id=post_id,
                    status="pending",
                )

        return {
            "latitude": None,
            "longitude": None,
            "confidence": "unknown",
            "map_location_id": None,
            "source": "none",
        }

    if conn is not None:
        return await _run(conn)

    await ensure_schema()
    pool = await get_pool()
    async with pool.acquire() as local_conn:
        return await _run(local_conn)

async def _backfill_dictionary_links(conn: asyncpg.Connection) -> None:
    posts = await conn.fetch(
        """
        SELECT id, region_detected, fish_detected, region_id, fish_species_id,
               location_raw, location_normalized, location_type,
               location_region_name, location_area_name, location_place_name, geocode_query,
               latitude, longitude, map_location_id, location_confidence
        FROM posts
        WHERE (region_id IS NULL AND NULLIF(BTRIM(COALESCE(region_detected, '')), '') IS NOT NULL)
           OR (fish_species_id IS NULL AND NULLIF(BTRIM(COALESCE(fish_detected, '')), '') IS NOT NULL)
           OR (
                (latitude IS NULL OR longitude IS NULL OR map_location_id IS NULL OR NULLIF(BTRIM(COALESCE(location_confidence, '')), '') IS NULL)
                AND NULLIF(BTRIM(COALESCE(location_type, '')), '') IS NOT NULL
              )
        """
    )
    for row in posts:
        region_id = row["region_id"]
        fish_species_id = row["fish_species_id"]
        if region_id is None:
            region_id = await resolve_region_id(row["region_detected"] or "", conn=conn)
        if fish_species_id is None:
            fish_species_id = await resolve_fish_species_id(row["fish_detected"] or "", conn=conn)
        map_result = {
            "latitude": row["latitude"],
            "longitude": row["longitude"],
            "confidence": row["location_confidence"] or "",
            "map_location_id": row["map_location_id"],
        }
        has_exact = normalize_lookup_value(str(row["location_confidence"] or "")) == "exact"
        needs_map_backfill = (
            not has_exact and
            (row["latitude"] is None or row["longitude"] is None or row["map_location_id"] is None or not str(row["location_confidence"] or "").strip())
        )
        if needs_map_backfill:
            map_result = await resolve_map_location(
                location_raw=row["location_raw"] or "",
                location_normalized=row["location_normalized"] or "",
                location_type=row["location_type"] or "unknown",
                region_id=region_id,
                geocode_query=row["geocode_query"] or "",
                location_area_name=row["location_area_name"] or "",
                location_place_name=row["location_place_name"] or "",
                post_id=row["id"],
                allow_geocode=False,
                conn=conn,
            )

        await conn.execute(
            """
            UPDATE posts
            SET region_id = COALESCE($1, region_id),
                fish_species_id = COALESCE($2, fish_species_id),
                latitude = CASE
                    WHEN COALESCE(location_confidence, '') = 'exact' AND latitude IS NOT NULL AND longitude IS NOT NULL THEN latitude
                    ELSE COALESCE($3, latitude)
                END,
                longitude = CASE
                    WHEN COALESCE(location_confidence, '') = 'exact' AND latitude IS NOT NULL AND longitude IS NOT NULL THEN longitude
                    ELSE COALESCE($4, longitude)
                END,
                map_location_id = CASE
                    WHEN COALESCE(location_confidence, '') = 'exact' AND map_location_id IS NOT NULL THEN map_location_id
                    ELSE COALESCE($5, map_location_id)
                END,
                location_confidence = CASE
                    WHEN COALESCE(location_confidence, '') = 'exact' AND latitude IS NOT NULL AND longitude IS NOT NULL THEN location_confidence
                    ELSE COALESCE(NULLIF($6, ''), location_confidence, 'unknown')
                END
            WHERE id = $7
            """,
            region_id,
            fish_species_id,
            map_result.get("latitude"),
            map_result.get("longitude"),
            map_result.get("map_location_id"),
            map_result.get("confidence") or "unknown",
            row["id"],
        )

    settings = await conn.fetch(
        """
        SELECT user_id, city, fish, region_id, fish_species_id
        FROM push_settings
        WHERE (region_id IS NULL AND NULLIF(BTRIM(COALESCE(city, '')), '') IS NOT NULL)
           OR (fish_species_id IS NULL AND NULLIF(BTRIM(COALESCE(fish, '')), '') IS NOT NULL)
        """
    )
    for row in settings:
        region_id = row["region_id"]
        fish_species_id = row["fish_species_id"]
        if region_id is None:
            region_id = await resolve_region_id(row["city"] or "", conn=conn)
        if fish_species_id is None:
            fish_species_id = await resolve_fish_species_id(row["fish"] or "", conn=conn)
        await conn.execute(
            """
            UPDATE push_settings
            SET region_id = COALESCE($1, region_id),
                fish_species_id = COALESCE($2, fish_species_id)
            WHERE user_id = $3
            """,
            region_id,
            fish_species_id,
            row["user_id"],
        )

async def backfill_post_map_locations(limit: int = 500) -> int:
    await ensure_schema()
    pool = await get_pool()
    updated = 0
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT id, location_raw, location_normalized, location_type,
                   location_area_name, location_place_name, geocode_query,
                   region_id, latitude, longitude, map_location_id, location_confidence
            FROM posts
            WHERE map_location_id IS NULL
              AND NULLIF(BTRIM(COALESCE(location_normalized, '')), '') IS NOT NULL
            ORDER BY published_at DESC NULLS LAST
            LIMIT $1
            """,
            max(1, int(limit)),
        )
        for row in rows:
            if (
                normalize_lookup_value(str(row["location_confidence"] or "")) == "exact"
                and row["latitude"] is not None
                and row["longitude"] is not None
            ):
                continue

            map_result = await resolve_map_location(
                location_raw=row["location_raw"] or "",
                location_normalized=row["location_normalized"] or "",
                location_type=row["location_type"] or "unknown",
                region_id=row["region_id"],
                geocode_query=row["geocode_query"] or "",
                location_area_name=row["location_area_name"] or "",
                location_place_name=row["location_place_name"] or "",
                post_id=row["id"],
                allow_geocode=True,
                conn=conn,
            )
            await conn.execute(
                """
                UPDATE posts
                SET latitude = CASE
                        WHEN COALESCE(location_confidence, '') = 'exact' AND latitude IS NOT NULL AND longitude IS NOT NULL THEN latitude
                        ELSE $1
                    END,
                    longitude = CASE
                        WHEN COALESCE(location_confidence, '') = 'exact' AND latitude IS NOT NULL AND longitude IS NOT NULL THEN longitude
                        ELSE $2
                    END,
                    map_location_id = CASE
                        WHEN COALESCE(location_confidence, '') = 'exact' AND map_location_id IS NOT NULL THEN map_location_id
                        ELSE $3
                    END,
                    location_confidence = CASE
                        WHEN COALESCE(location_confidence, '') = 'exact' AND latitude IS NOT NULL AND longitude IS NOT NULL THEN location_confidence
                        ELSE COALESCE(NULLIF($4, ''), location_confidence, 'unknown')
                    END
                WHERE id = $5
                """,
                map_result.get("latitude"),
                map_result.get("longitude"),
                map_result.get("map_location_id"),
                map_result.get("confidence") or "unknown",
                row["id"],
            )
            updated += 1
    return updated

async def ensure_schema(force: bool = False) -> None:
    """Checks schema readiness and seeds initial data."""
    global _schema_ready
    if _schema_ready and not force:
        return

    async with _schema_lock:
        if _schema_ready and not force:
            return

        pool = await get_pool()
        async with pool.acquire() as conn:
            users_exists = await _has_column(conn, "users", "id")
            if not users_exists:
                logger.warning("Tables are missing. Please run migrations. Seeding skipped.")
                return
                
            async with conn.transaction():
                await _seed_dictionary_rows(conn, "regions", REGION_DICTIONARY_SEED)
                await _seed_dictionary_rows(conn, "fish_species", FISH_SPECIES_DICTIONARY_SEED)
                await _seed_map_locations(conn)
                await _backfill_dictionary_links(conn)

        _schema_ready = True
        logger.info("PostgreSQL schema is ready and seeded")

async def upsert_telegram_channel(
    chat_id: int,
    username: str = "",
    title: str = "",
    conn: Optional[asyncpg.Connection] = None,
) -> int:
    if chat_id is None:
        raise ValueError("chat_id is required")

    clean_username = str(username or "").strip().lstrip("@")
    clean_title = str(title or "").strip()

    async def _run(channel_conn: asyncpg.Connection) -> int:
        row = await channel_conn.fetchrow(
            """
            INSERT INTO telegram_channels (telegram_chat_id, username, title)
            VALUES ($1, $2, $3)
            ON CONFLICT (telegram_chat_id)
            DO UPDATE SET
                username = CASE
                    WHEN EXCLUDED.username IS NOT NULL AND EXCLUDED.username <> ''
                    THEN EXCLUDED.username
                    ELSE telegram_channels.username
                END,
                title = CASE
                    WHEN EXCLUDED.title IS NOT NULL AND EXCLUDED.title <> ''
                    THEN EXCLUDED.title
                    ELSE telegram_channels.title
                END,
                updated_at = NOW()
            RETURNING id
            """,
            int(chat_id),
            clean_username,
            clean_title,
        )
        if row is None:
            raise RuntimeError("failed to upsert telegram channel")
        return int(row["id"])

    if conn is not None:
        return await _run(conn)

    await ensure_schema()
    pool = await get_pool()
    async with pool.acquire() as local_conn:
        return await _run(local_conn)

def generate_user_id() -> str:
    return uuid.uuid4().hex[:12]

async def create_user(name: str, phone: str, city: str, fish: str = "") -> dict[str, Any]:
    await ensure_schema()
    user_id = generate_user_id()
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            region_id = await resolve_region_id(city, conn=conn)
            fish_species_id = await resolve_fish_species_id(fish, conn=conn)
            row = await conn.fetchrow("""
                INSERT INTO users (id, phone, name, city, fish, sheets_sync_status, updated_at)
                VALUES ($1, $2, $3, $4, $5, 'pending', NOW())
                ON CONFLICT (phone) DO UPDATE SET
                    name = EXCLUDED.name,
                    city = EXCLUDED.city,
                    fish = EXCLUDED.fish,
                    sheets_sync_status = 'pending',
                    updated_at = NOW()
                RETURNING id, phone, name, city, fish, created_at
            """, user_id, phone, name, city, fish)
            await conn.execute("""
                INSERT INTO push_settings (user_id, city, fish, region_id, fish_species_id, updated_at)
                VALUES ($1, $2, $3, $4, $5, NOW())
                ON CONFLICT (user_id) DO UPDATE SET
                    city = EXCLUDED.city,
                    fish = EXCLUDED.fish,
                    region_id = EXCLUDED.region_id,
                    fish_species_id = EXCLUDED.fish_species_id,
                    updated_at = NOW()
            """, row["id"], city, fish, region_id, fish_species_id)
    return dict(row)

async def update_user(user_id: str, name: str, city: str, fish: str = "") -> Optional[dict[str, Any]]:
    await ensure_schema()
    pool = await get_pool()
    async with pool.acquire() as conn:
        async with conn.transaction():
            region_id = await resolve_region_id(city, conn=conn)
            fish_species_id = await resolve_fish_species_id(fish, conn=conn)
            row = await conn.fetchrow("""
                UPDATE users
                SET name = $2,
                    city = $3,
                    fish = $4,
                    sheets_sync_status = 'pending',
                    updated_at = NOW()
                WHERE id = $1
                RETURNING id, phone, name, city, fish, created_at
            """, user_id, name, city, fish)
            if row:
                await conn.execute("""
                    INSERT INTO push_settings (user_id, city, fish, region_id, fish_species_id, updated_at)
                    VALUES ($1, $2, $3, $4, $5, NOW())
                    ON CONFLICT (user_id) DO UPDATE SET
                        city = EXCLUDED.city,
                        fish = EXCLUDED.fish,
                        region_id = EXCLUDED.region_id,
                        fish_species_id = EXCLUDED.fish_species_id,
                        updated_at = NOW()
                """, user_id, city, fish, region_id, fish_species_id)
    return dict(row) if row else None

async def mark_user_sheet_sync(user_id: str, ok: bool, error: str = "") -> None:
    status = "synced" if ok else "pending"
    await execute("""
        UPDATE users
        SET sheets_sync_status = $2,
            sheets_last_error = $3,
            sheets_synced_at = CASE WHEN $2 = 'synced' THEN NOW() ELSE sheets_synced_at END,
            updated_at = NOW()
        WHERE id = $1
    """, user_id, status, (error or "")[:500])

async def get_pending_sheet_users(limit: int = 100) -> list[dict[str, Any]]:
    rows = await fetch("""
        SELECT id, phone, name, city, fish, created_at
        FROM users
        WHERE sheets_sync_status = 'pending'
        ORDER BY updated_at ASC
        LIMIT $1
    """, limit)
    return [dict(row) for row in rows]
