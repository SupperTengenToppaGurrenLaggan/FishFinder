import logging
import re
from typing import Any, Optional

import asyncpg
import httpx

logger = logging.getLogger("map_geocoder")

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_USER_AGENT = "FishFinderBot/1.0 (+https://fishfinder.local)"


def _norm(value: str) -> str:
    normalized = (value or "").casefold().replace("ё", "е")
    normalized = re.sub(r"[‐‑‒–—−]", "-", normalized)
    normalized = re.sub(r"[\u00a0\t\n\r]+", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized.strip(" \t.,;:!?()[]{}\"'`«»")


def _type_score(location_type: str, geocoder_class: str, geocoder_type: str) -> int:
    expected = _norm(location_type)
    gc = _norm(geocoder_class)
    gt = _norm(geocoder_type)
    if expected in {"", "unknown"}:
        return 0

    mapping = {
        "river": {("waterway", "river"), ("natural", "water"), ("waterway", "stream")},
        "lake": {("natural", "water"), ("natural", "lake"), ("water", "lake")},
        "bay": {("natural", "bay"), ("natural", "water"), ("water", "bay")},
        "city": {("place", "city"), ("place", "town"), ("boundary", "administrative")},
        "area": {("boundary", "administrative"), ("place", "region"), ("place", "state")},
        "island": {("place", "island"), ("natural", "island")},
        "cape": {("natural", "cape"), ("place", "cape")},
        "channel": {("waterway", "canal"), ("waterway", "river"), ("natural", "water")},
        "reservoir": {("natural", "water"), ("water", "reservoir")},
        "sea": {("natural", "sea"), ("natural", "water")},
        "district": {("boundary", "administrative"), ("place", "suburb")},
        "settlement": {("place", "village"), ("place", "hamlet"), ("place", "town"), ("place", "suburb")},
    }
    expected_pairs = mapping.get(expected, set())
    return 3 if (gc, gt) in expected_pairs else 0


def _score_result(item: dict[str, Any], expected_region: str, location_type: str) -> int:
    display_name = _norm(str(item.get("display_name") or ""))
    geocoder_class = str(item.get("class") or "")
    geocoder_type = str(item.get("type") or "")
    country_code = _norm(str(item.get("address", {}).get("country_code") or item.get("country_code") or ""))

    score = 0
    if country_code == "ru" or "россия" in display_name:
        score += 4
    expected_region_norm = _norm(expected_region)
    if expected_region_norm and expected_region_norm in display_name:
        score += 4
    score += _type_score(location_type, geocoder_class, geocoder_type)
    if country_code and country_code != "ru":
        score -= 10
    return score


def _classify_confidence(score: int) -> str:
    if score >= 9:
        return "exact"
    if score >= 6:
        return "approximate"
    return "unknown"


async def geocode_location_query(
    location_normalized: str,
    expected_region: str = "",
    location_type: str = "",
    conn: Optional[asyncpg.Connection] = None,
) -> dict[str, Any]:
    query = (location_normalized or "").strip()
    if not query:
        return {
            "latitude": None,
            "longitude": None,
            "display_name": "",
            "geocoder_class": "",
            "geocoder_type": "",
            "confidence": "unknown",
            "raw_results": [],
            "source": "none",
        }

    params = {
        "format": "jsonv2",
        "q": query,
        "limit": 5,
        "countrycodes": "ru",
        "accept-language": "ru",
        "addressdetails": 1,
    }
    headers = {"User-Agent": NOMINATIM_USER_AGENT}

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(8.0, connect=5.0)) as client:
            response = await client.get(NOMINATIM_URL, params=params, headers=headers)
            response.raise_for_status()
            results = response.json()
    except Exception:
        logger.exception("Nominatim request failed")
        return {
            "latitude": None,
            "longitude": None,
            "display_name": "",
            "geocoder_class": "",
            "geocoder_type": "",
            "confidence": "unknown",
            "raw_results": [],
            "source": "error",
        }

    if not isinstance(results, list):
        results = []

    best_item: Optional[dict[str, Any]] = None
    best_score = -10_000
    for item in results:
        if not isinstance(item, dict):
            continue
        score = _score_result(item, expected_region, location_type)
        if score > best_score:
            best_score = score
            best_item = item

    if not best_item:
        payload = {
            "latitude": None,
            "longitude": None,
            "display_name": "",
            "geocoder_class": "",
            "geocoder_type": "",
            "confidence": "unknown",
            "raw_results": results,
            "source": "nominatim",
        }
    else:
        try:
            latitude = float(best_item.get("lat"))
            longitude = float(best_item.get("lon"))
        except Exception:
            latitude = None
            longitude = None
        payload = {
            "latitude": latitude,
            "longitude": longitude,
            "display_name": str(best_item.get("display_name") or ""),
            "geocoder_class": str(best_item.get("class") or ""),
            "geocoder_type": str(best_item.get("type") or ""),
            "confidence": _classify_confidence(best_score),
            "raw_results": results,
            "source": "nominatim",
        }

    return payload
