import re


MARKER_LINE_RE = re.compile(r"^\s*(регион|место|локация)\s*(?::|-)\s*(.*?)\s*$", re.IGNORECASE)

_NUMERIC_CAPE_WORDS = {
    "1": "первый",
    "2": "второй",
    "3": "третий",
    "4": "четвертый",
    "5": "пятый",
}


def _norm(value: str) -> str:
    value = (value or "").casefold().replace("ё", "е")
    value = re.sub(r"[‐‑‒–—−]", "-", value)
    value = re.sub(r"[\u00a0\t]+", " ", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip(" \t,.;:!?()[]{}\"'`«»")


def _clean_part(value: str) -> str:
    raw = (value or "").strip()
    raw = re.sub(r"\s+", " ", raw)
    return raw.strip(" \t,.;:")


def _title_ru(part: str) -> str:
    chunks = []
    for token in re.split(r"(\s+|-)", part):
        if token.isspace() or token == "-":
            chunks.append(token)
        else:
            chunks.append(token[:1].upper() + token[1:])
    return "".join(chunks).strip()


def _normalize_numeric_cape(low: str) -> str:
    match = re.match(r"^(?P<num>[1-5])\s*[- ]?\s*мыс$", low)
    if not match:
        match = re.match(r"^мыс\s*(?P<num>[1-5])$", low)
    if not match:
        return ""
    word = _NUMERIC_CAPE_WORDS.get(match.group("num"))
    if not word:
        return ""
    return f"{word[:1].upper()}{word[1:]} мыс"


def normalize_location_part(part: str) -> str:
    source = _clean_part(part)
    if not source:
        return ""
    low = _norm(source)

    numeric_cape = _normalize_numeric_cape(low)
    if numeric_cape:
        return numeric_cape

    river = re.match(r"^р(?:\.|-|\s)\s*(.+)$", low)
    if river:
        return f"река {_title_ru(river.group(1).strip())}"

    lake = re.match(r"^оз(?:\.|-|\s)\s*(.+)$", low)
    if lake:
        return f"озеро {_title_ru(lake.group(1).strip())}"

    village = re.match(r"^(?:пос|п)(?:\.|\s)\s*(.+)$", low)
    if village:
        return f"поселок {_title_ru(village.group(1).strip())}"

    selo = re.match(r"^с(?:\.|\s)\s*(.+)$", low)
    if selo:
        return f"село {_title_ru(selo.group(1).strip())}"

    return source


def _looks_like_region(part: str) -> bool:
    low = _norm(part)
    keywords = ("край", "область", "республика", "автономный округ", "ао", "округ")
    return any(word in low for word in keywords)


def detect_location_type_from_part(part: str) -> str:
    low = _norm(part)
    if not low:
        return "unknown"

    if _normalize_numeric_cape(low):
        return "cape"

    rules = [
        ("cape", [r"^мыс\s+", r"\sмыс$"]),
        ("island", [r"^остров\s+", r"\sостров$"]),
        ("bay", [r"^бухта\s+", r"\sбухта$", r"^залив\s+", r"\sзалив$"]),
        ("lake", [r"^озеро\s+", r"\sозеро$", r"^оз\.\s*", r"^оз-\s*"]),
        ("river", [r"^река\s+", r"\sрека$", r"^р\.\s*", r"^р-\s*", r"^р\s+"]),
        ("sea", [r"^море\s+", r"\sморе$"]),
        ("channel", [r"^канал\s+", r"\sканал$"]),
        ("reservoir", [r"^водохранилище\s+", r"\sводохранилище$"]),
        ("district", [r"^район\s+", r"\sрайон$"]),
        ("settlement", [r"^пос[её]лок\s+", r"^село\s+", r"^деревня\s+", r"^город\s+", r"^г\.\s+"]),
    ]
    for value, patterns in rules:
        if any(re.search(pattern, low) for pattern in patterns):
            return value

    if _looks_like_region(part):
        return "area"

    if re.search(r"(?:ск|ово|ево|ино|ичанка|овка|евка)$", low):
        return "settlement"
    return "unknown"


def _extract_marker_line(text: str) -> str:
    for line in (text or "").splitlines():
        match = MARKER_LINE_RE.match(line)
        if match:
            return _clean_part(match.group(2) or "")
    return ""


def _split_parts(raw: str) -> list[str]:
    if not raw:
        return []
    parts = []
    for chunk in raw.split(","):
        cleaned = _clean_part(chunk)
        if cleaned:
            parts.append(re.sub(r"\s{2,}", " ", cleaned))
    return parts


def extract_location(text: str) -> dict:
    raw = _extract_marker_line(text or "")
    parts = _split_parts(raw)
    if not raw:
        fallback_match = re.search(
            r"(?i)\b(р(?:\.|-)\s*[^,.;:\n]{2,80}|оз(?:\.|-)\s*[^,.;:\n]{2,80}|озеро\s+[^,.;:\n]{2,80}|река\s+[^,.;:\n]{2,80}|залив\s+[^,.;:\n]{2,80}|бухта\s+[^,.;:\n]{2,80}|мыс\s+[^,.;:\n]{2,80})",
            text or "",
        )
        if fallback_match:
            single = normalize_location_part(fallback_match.group(1))
            location_type = detect_location_type_from_part(single)
            query = f"{single}, Россия" if single else ""
            return {
                "region_detected": "",
                "location_raw": single,
                "location_parts": [single] if single else [],
                "location_region_name": "",
                "location_area_name": single if location_type in {"settlement", "unknown"} else "",
                "location_place_name": single if location_type not in {"settlement", "unknown"} else "",
                "location_normalized": query,
                "geocode_query": query,
                "location_type": location_type or "unknown",
            }
        return {
            "region_detected": "",
            "location_raw": "",
            "location_parts": [],
            "location_region_name": "",
            "location_area_name": "",
            "location_place_name": "",
            "location_normalized": "",
            "geocode_query": "",
            "location_type": "unknown",
        }

    normalized_parts = [normalize_location_part(part) for part in parts]
    return {
        "region_detected": "",
        "location_raw": ", ".join(parts) if parts else raw,
        "location_parts": normalized_parts,
        "location_region_name": "",
        "location_area_name": "",
        "location_place_name": "",
        "location_normalized": "",
        "geocode_query": "",
        "location_type": detect_location_type_from_part(normalized_parts[-1] if normalized_parts else ""),
    }
