import re
from typing import Dict, List, Optional

RU_MONTHS = {
    "января": 1, "январь": 1,
    "февраля": 2, "февраль": 2,
    "марта": 3, "март": 3,
    "апреля": 4, "апрель": 4,
    "мая": 5, "май": 5,
    "июня": 6, "июнь": 6,
    "июля": 7, "июль": 7,
    "августа": 8, "август": 8,
    "сентября": 9, "сентябрь": 9,
    "октября": 10, "октябрь": 10,
    "ноября": 11, "ноябрь": 11,
    "декабря": 12, "декабрь": 12,
}

BAIT_KEYWORDS = [
    "блесна", "блесну", "блесной", "воблер", "воблера", "резина", "силикон", "джиг",
    "червь", "червя", "мотыль", "поппер", "раттлин", "пилькер", "пилкер",
    "колебалка", "вертушка", "икра", "креветка", "креветку", "опарыш",
    "кукуруза", "бойлы", "живец", "малек", "малёк"
]

PLACE_KEYWORDS = [
    "регион", "место", "район", "локац", "бухт", "залив", "река", "р.", "озер", "озеро", "оз.",
    "водохранилищ", "пролив", "берег", "участок", "точка", "пруд", "канал", "карьер"
]

BITE_KEYWORDS = [
    "клев", "клёв", "клюет", "клюёт", "улов", "активн", "поклев", "поклёв", "выход", "ловится",
    "ловят", "поймал", "поймали", "пойман", "отчет", "отчёт", "спасибо за отчет", "спасибо за отчёт"
]

RECOMMENDATION_KEYWORDS = [
    "рекоменду", "совет", "лучше", "стоит", "можно", "оптималь", "выходить", "ехать", "работает", "ссылка каталог"
]

LABEL_VALUE_RE = re.compile(r"^\s*[•\-–—✔✅☑️\s]*{label}\s*[:\-–—]\s*(.+?)\s*$", re.IGNORECASE)
VALUE_SPLIT_RE = re.compile(r"\s*(?:,|;|/|\\|\+|\s+и\s+|\s+или\s+)\s*", re.IGNORECASE)

# Частые рыбы нужны не как жёсткий справочник выбора, а как fallback для постов,
# где автор написал рыбу без строки "Рыба:". Профиль пользователя не ограничивается этим списком.
COMMON_FISH_WORDS = [
    "карп", "сазан", "карась", "окунь", "щука", "судак", "сом", "лещ", "плотва", "кета", "горбуша",
    "лосось", "форель", "хариус", "таймень", "налим", "ротан", "ерш", "ёрш", "минтай", "камбала",
    "треска", "корюшка", "навага", "терпуг", "голец", "чавыча", "кижуч", "нерка"
]

def normalize_text(value: str) -> str:
    value = (value or "").casefold().replace("ё", "е")
    value = re.sub(r"[\u00a0\t]+", " ", value)
    value = re.sub(r"[^0-9a-zа-я+\- ]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()

def clean_text_lines(text: str) -> List[str]:
    lines = []
    for line in (text or "").splitlines():
        value = line.strip("•-–—✔✅☑️ \t")
        if value:
            lines.append(value)
    return lines

def _line_value_after_separator(line: str) -> str:
    match = re.match(r"^\s*[^:—–\-]+\s*[:—–\-]\s*(.+?)\s*$", line)
    if match:
        return match.group(1).strip()
    return line.strip()

def split_values(value: str) -> List[str]:
    """Разбивает пользовательские списки рыб/регионов: 'карп, окунь карась'.

    Запятые/точки с запятой/слэш/плюс считаются явными разделителями. Если явных
    разделителей нет, строка остаётся одним значением; дополнительно для поиска ниже
    используется сравнение по отдельным словам, поэтому 'карп окунь карась' тоже работает.
    """
    raw = (value or "").strip()
    if not raw:
        return []
    if re.search(r"[,;/\\+]|\s+и\s+|\s+или\s+", raw, flags=re.IGNORECASE):
        parts = [p.strip(" .:;,-–—\t") for p in VALUE_SPLIT_RE.split(raw) if p.strip(" .:;,-–—\t")]
        return list(dict.fromkeys(parts))
    return [raw]

def tokens_for_matching(value: str) -> List[str]:
    values = split_values(value)
    tokens: List[str] = []
    for item in values or [value]:
        norm = normalize_text(item)
        if norm and norm not in tokens:
            tokens.append(norm)
        # В профиле часто вводят без запятых: "карп окунь карась". Для рыб это должно
        # означать несколько любимых рыб, поэтому добавляем отдельные слова.
        for word in norm.split():
            if len(word) >= 3 and word not in tokens:
                tokens.append(word)
    return tokens

def extract_labeled_value(text: str, labels: List[str]) -> str:
    for line in clean_text_lines(text):
        line_norm = normalize_text(line)
        for label in labels:
            label_norm = normalize_text(label)
            if line_norm == label_norm:
                continue
            if line_norm.startswith(label_norm + " ") or line_norm.startswith(label_norm + "-"):
                return _line_value_after_separator(line)
            pattern = LABEL_VALUE_RE.pattern.format(label=re.escape(label))
            match = re.match(pattern, line, flags=re.IGNORECASE)
            if match:
                return match.group(1).strip()
    return ""

def first_matching_line(lines: List[str], keywords: List[str]) -> str:
    for line in lines:
        lower = normalize_text(line)
        if any(normalize_text(keyword) in lower for keyword in keywords):
            return line
    return ""

def extract_fishes_from_text(text: str) -> List[str]:
    labeled = extract_labeled_value(text, ["рыба", "вид рыбы", "рыбка"])
    found: List[str] = []
    seen = set()

    def add_fish(value: str) -> None:
        clean = (value or "").strip()
        norm = normalize_text(clean)
        if clean and norm and norm not in seen:
            seen.add(norm)
            found.append(clean)

    for item in split_values(labeled):
        add_fish(item)

    # Fallback: ищем частые названия рыб в свободном тексте. Это покрывает посты типа
    # "Кета на пилькер...", когда поля "Рыба:" нет.
    text_norm = normalize_text(text)
    for fish in COMMON_FISH_WORDS:
        fish_norm = normalize_text(fish)
        if re.search(rf"(^|\s){re.escape(fish_norm)}(?:а|у|ом|е|ы|ов|ей)?(?=\s|$)", text_norm):
            add_fish("ерш" if fish_norm == "ерш" else fish)
    return found

def extract_fish_from_text(text: str) -> str:
    return ", ".join(extract_fishes_from_text(text))

def extract_region_from_text(text: str) -> str:
    region = extract_labeled_value(text, ["регион", "место", "локация", "локац", "район", "точка"])
    if region:
        return region
    place_line = first_matching_line(clean_text_lines(text), PLACE_KEYWORDS)
    return _line_value_after_separator(place_line) if place_line else ""

def _any_token_matches(query: str, field_value: str, text: str) -> bool:
    tokens = tokens_for_matching(query)
    if not tokens:
        return False
    haystack = normalize_text(" ".join([field_value or "", text or ""]))
    if not haystack:
        return False
    for token in tokens:
        if token in haystack:
            return True
        words = [w for w in token.split() if len(w) >= 3]
        if words and all(w in haystack for w in words):
            return True
    return False

def matches_region(text: str, region: str, detected_region: str = "") -> bool:
    # У пользователя может быть несколько регионов. Пост содержит максимум один регион.
    return _any_token_matches(region, detected_region or extract_region_from_text(text), text)

def matches_fish(text: str, fish: str, detected_fish: str = "") -> bool:
    # Совпадение есть, если хотя бы одна рыба пользователя есть в посте.
    return _any_token_matches(fish, detected_fish or extract_fish_from_text(text), text)

def extract_bait(text: str) -> str:
    text_norm = normalize_text(text)
    found = []
    for bait in BAIT_KEYWORDS:
        if normalize_text(bait) in text_norm:
            found.append(bait)
    return ", ".join(dict.fromkeys(found)) if found else "Не указано в посте"

def extract_post_details(text: str, region: str, fish: str) -> Dict[str, str]:
    lines = clean_text_lines(text)
    joined = "\n".join(lines) if lines else (text or "")
    detected_fish = extract_fish_from_text(text) or fish
    detected_region = extract_region_from_text(text) or region

    title = f"Рыба: {detected_fish}" if detected_fish else "Рыболовная сводка"
    if not detected_fish and lines:
        title = lines[0] if len(lines[0]) <= 120 else lines[0][:117] + "..."

    summary = "Информация не найдена"
    if lines:
        summary_source = " ".join(lines[:3])
        summary = summary_source[:240] + ("..." if len(summary_source) > 240 else "")

    return {
        "title": title,
        "summary": summary,
        "place": detected_region or region,
        "bait": extract_bait(text),
        "bite": first_matching_line(lines, BITE_KEYWORDS) or "По посту нет явного описания активности клёва",
        "recommendation": first_matching_line(lines, RECOMMENDATION_KEYWORDS) or "Рекомендуется проверить полный текст поста",
        "full_text": joined,
        "fish_detected": detected_fish,
        "region_detected": detected_region,
    }

URL_RE = re.compile(r"https?://[^\s)\]}>,]+", re.IGNORECASE)

def extract_links(text: str) -> List[str]:
    if not text:
        return []
    links = []
    for match in URL_RE.finditer(text):
        link = match.group(0).strip().rstrip(".,;:!?)]}")
        if link and link not in links:
            links.append(link)
    return links
