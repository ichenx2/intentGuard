"""Agent 情境正規化：地名別名與日期時間格式。純函式，無外部相依。"""
import re
from datetime import datetime

_ALIASES = {
    "臺北車站": "台北車站",
    "台北火車站": "台北車站",
    "taipei main station": "台北車站",
    "台北車站": "台北車站",
    "桃園國際機場": "桃園機場",
    "台灣桃園國際機場": "桃園機場",
    "taoyuan airport": "桃園機場",
    "tpe": "桃園機場",
    "桃園機場": "桃園機場",
}

CANONICAL_INTENT_TYPE = "airport_transfer"

_INTENT_TYPE_ALIASES = {
    "airport_transfer",
    "book_transfer",
    "transfer_booking",
    "airport_pickup",
    "airport_shuttle",
    "book_airport_transfer",
    "airport transfer",
    "接送預訂",
    "機場接送",
    "機場接送預訂",
}

# intent_type / category → 中文標籤（授權卡「用途」顯示用）
LABELS_ZH = {
    "airport_transfer": "機場接送",
    "airport_lounge": "機場貴賓室",
    "hotel": "飯店住宿",
    "attraction_ticket": "景點門票",
    "concert_ticket": "演唱會門票",
    "other": "其他",
}

_DT_FORMAT = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")


def normalize_place(value):
    """回傳標準地名；不在別名表內則回傳去除前後空白的原字串。"""
    if not isinstance(value, str):
        return value
    text = value.strip()
    return _ALIASES.get(text.lower(), text)


def normalize_intent_type(value):
    """同義的 intent_type（如 book_transfer、接送預訂）統一為 airport_transfer；其他值原樣回傳。"""
    if not isinstance(value, str):
        return value
    text = value.strip()
    if text.lower() in _INTENT_TYPE_ALIASES:
        return CANONICAL_INTENT_TYPE
    return text


def label_zh(value):
    """intent_type 或 category 的中文標籤；未知值回傳原字串。"""
    if not isinstance(value, str):
        return value
    return LABELS_ZH.get(normalize_intent_type(value), value)


def normalize_datetime(value):
    """解析 ISO 8601 後輸出 YYYY-MM-DDTHH:MM（去掉秒數與時區）；無法解析時回傳原字串。"""
    if not isinstance(value, str):
        return value
    text = value.strip()
    candidate = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
    try:
        parsed = datetime.fromisoformat(candidate.replace(" ", "T", 1))
    except ValueError:
        return text
    return parsed.strftime("%Y-%m-%dT%H:%M")


def is_normalized_datetime(value: str) -> bool:
    return bool(_DT_FORMAT.match(value))
