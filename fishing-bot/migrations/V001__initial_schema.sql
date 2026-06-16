-- V001__initial_schema.sql
-- Начальная миграция: создаёт полную схему БД из ensure_schema() в db.py.
-- BASELINE: если таблица users уже существует, migration runner
-- отмечает эту версию применённой без выполнения SQL (см. migrate.py).

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ── Справочные таблицы ────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    phone TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    city TEXT NOT NULL,
    fish TEXT DEFAULT '',
    sheets_sync_status TEXT NOT NULL DEFAULT 'pending',
    sheets_last_error TEXT DEFAULT '',
    sheets_synced_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS regions (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    normalized_name TEXT NOT NULL UNIQUE,
    aliases TEXT[] NOT NULL DEFAULT '{}',
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    default_zoom DOUBLE PRECISION DEFAULT 7,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT regions_latitude_range_chk
        CHECK (latitude IS NULL OR (latitude >= -90 AND latitude <= 90)),
    CONSTRAINT regions_longitude_range_chk
        CHECK (longitude IS NULL OR (longitude >= -180 AND longitude <= 180))
);

CREATE TABLE IF NOT EXISTS fish_species (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    normalized_name TEXT NOT NULL UNIQUE,
    aliases TEXT[] NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ── Таблицы каналов и постов ──────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS telegram_channels (
    id BIGSERIAL PRIMARY KEY,
    telegram_chat_id BIGINT NOT NULL UNIQUE,
    username TEXT DEFAULT '',
    title TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS map_locations (
    id BIGSERIAL PRIMARY KEY,
    region_id BIGINT REFERENCES regions(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    location_type TEXT NOT NULL DEFAULT 'unknown',
    aliases TEXT[] NOT NULL DEFAULT '{}',
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    confidence TEXT NOT NULL DEFAULT 'exact',
    source TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT map_locations_region_name_type_unique
        UNIQUE (region_id, normalized_name, location_type),
    CONSTRAINT map_locations_latitude_range_chk
        CHECK (latitude >= -90 AND latitude <= 90),
    CONSTRAINT map_locations_longitude_range_chk
        CHECK (longitude >= -180 AND longitude <= 180),
    CONSTRAINT map_locations_confidence_chk
        CHECK (confidence IN ('exact', 'approximate', 'unknown')),
    CONSTRAINT map_locations_type_chk
        CHECK (location_type IN ('river','lake','bay','city','area','island','cape','channel','reservoir','sea','district','settlement','unknown'))
);

CREATE TABLE IF NOT EXISTS posts (
    id BIGSERIAL PRIMARY KEY,
    telegram_channel_id BIGINT NOT NULL REFERENCES telegram_channels(id) ON DELETE CASCADE,
    message_id BIGINT NOT NULL,
    published_at TIMESTAMPTZ NOT NULL,
    text TEXT,
    region_detected TEXT DEFAULT '',
    fish_detected TEXT DEFAULT '',
    location_raw TEXT DEFAULT '',
    location_normalized TEXT DEFAULT '',
    location_type TEXT DEFAULT '',
    location_region_name TEXT DEFAULT '',
    location_area_name TEXT DEFAULT '',
    location_place_name TEXT DEFAULT '',
    geocode_query TEXT DEFAULT '',
    location_confidence TEXT DEFAULT '',
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    map_location_id BIGINT REFERENCES map_locations(id) ON DELETE SET NULL,
    region_id BIGINT REFERENCES regions(id) ON DELETE SET NULL,
    fish_species_id BIGINT REFERENCES fish_species(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT posts_channel_message_unique
        UNIQUE (telegram_channel_id, message_id)
);

CREATE TABLE IF NOT EXISTS push_settings (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    notifications_enabled BOOLEAN DEFAULT FALSE,
    fcm_token TEXT DEFAULT '',
    city TEXT DEFAULT '',
    fish TEXT DEFAULT '',
    region_id BIGINT REFERENCES regions(id) ON DELETE SET NULL,
    fish_species_id BIGINT REFERENCES fish_species(id) ON DELETE SET NULL,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS map_location_candidates (
    id BIGSERIAL PRIMARY KEY,
    region_id BIGINT REFERENCES regions(id) ON DELETE SET NULL,
    location_raw TEXT DEFAULT '',
    location_normalized TEXT NOT NULL,
    normalized_name TEXT NOT NULL,
    location_type TEXT NOT NULL DEFAULT 'unknown',
    latitude DOUBLE PRECISION,
    longitude DOUBLE PRECISION,
    confidence TEXT NOT NULL DEFAULT 'unknown',
    source TEXT DEFAULT '',
    geocoder_display_name TEXT DEFAULT '',
    geocoder_class TEXT DEFAULT '',
    geocoder_type TEXT DEFAULT '',
    post_id BIGINT REFERENCES posts(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    CONSTRAINT map_location_candidates_region_name_type_unique
        UNIQUE (region_id, normalized_name, location_type),
    CONSTRAINT map_location_candidates_latitude_range_chk
        CHECK (latitude IS NULL OR (latitude >= -90 AND latitude <= 90)),
    CONSTRAINT map_location_candidates_longitude_range_chk
        CHECK (longitude IS NULL OR (longitude >= -180 AND longitude <= 180)),
    CONSTRAINT map_location_candidates_confidence_chk
        CHECK (confidence IN ('exact', 'approximate', 'region_center', 'unknown')),
    CONSTRAINT map_location_candidates_status_chk
        CHECK (status IN ('pending', 'auto_approved', 'approved', 'rejected')),
    CONSTRAINT map_location_candidates_type_chk
        CHECK (location_type IN ('river','lake','bay','city','area','island','cape','channel','reservoir','sea','district','settlement','unknown'))
);

-- ── Индексы ───────────────────────────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_posts_published_at ON posts(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_posts_region_detected ON posts(region_detected);
CREATE INDEX IF NOT EXISTS idx_posts_fish_detected ON posts(fish_detected);
CREATE INDEX IF NOT EXISTS idx_posts_location_type ON posts(location_type);
CREATE INDEX IF NOT EXISTS idx_posts_location_region_name ON posts(location_region_name);
CREATE INDEX IF NOT EXISTS idx_posts_location_area_name ON posts(location_area_name);
CREATE INDEX IF NOT EXISTS idx_posts_location_place_name ON posts(location_place_name);
CREATE INDEX IF NOT EXISTS idx_posts_geocode_query ON posts(geocode_query);
CREATE INDEX IF NOT EXISTS idx_posts_channel_message ON posts(telegram_channel_id, message_id);
CREATE INDEX IF NOT EXISTS idx_posts_region_id ON posts(region_id);
CREATE INDEX IF NOT EXISTS idx_posts_fish_species_id ON posts(fish_species_id);
CREATE INDEX IF NOT EXISTS idx_posts_map_location_id ON posts(map_location_id);
CREATE INDEX IF NOT EXISTS idx_posts_location_confidence ON posts(location_confidence);

CREATE INDEX IF NOT EXISTS idx_telegram_channels_chat_id ON telegram_channels(telegram_chat_id);
CREATE INDEX IF NOT EXISTS idx_telegram_channels_username ON telegram_channels(username);

CREATE INDEX IF NOT EXISTS idx_push_settings_enabled ON push_settings(notifications_enabled);
CREATE INDEX IF NOT EXISTS idx_push_settings_city ON push_settings(city);
CREATE INDEX IF NOT EXISTS idx_push_settings_region_id ON push_settings(region_id);
CREATE INDEX IF NOT EXISTS idx_push_settings_fish_species_id ON push_settings(fish_species_id);

CREATE INDEX IF NOT EXISTS idx_regions_normalized_name ON regions(normalized_name);
CREATE INDEX IF NOT EXISTS idx_regions_aliases ON regions USING GIN (aliases);
CREATE INDEX IF NOT EXISTS idx_regions_coordinates ON regions(latitude, longitude);

CREATE INDEX IF NOT EXISTS idx_fish_species_normalized_name ON fish_species(normalized_name);
CREATE INDEX IF NOT EXISTS idx_fish_species_aliases ON fish_species USING GIN (aliases);

CREATE INDEX IF NOT EXISTS idx_map_locations_region_id ON map_locations(region_id);
CREATE INDEX IF NOT EXISTS idx_map_locations_normalized_name ON map_locations(normalized_name);
CREATE INDEX IF NOT EXISTS idx_map_locations_type ON map_locations(location_type);
CREATE INDEX IF NOT EXISTS idx_map_locations_aliases ON map_locations USING GIN (aliases);

CREATE INDEX IF NOT EXISTS idx_map_location_candidates_region_id ON map_location_candidates(region_id);
CREATE INDEX IF NOT EXISTS idx_map_location_candidates_normalized_name ON map_location_candidates(normalized_name);
CREATE INDEX IF NOT EXISTS idx_map_location_candidates_status ON map_location_candidates(status);
CREATE INDEX IF NOT EXISTS idx_map_location_candidates_type ON map_location_candidates(location_type);
