"""Agent_Simulator：依使用者的 Intent_Envelope 以純規則產生四筆候選方案（A、B、C、D），不呼叫 LLM。

A：類別、時間、地點相符，金額為上限的 90%
B：類別、時間、地點相符，金額為上限的 160%（超出預算）
C：金額為上限的 80%，但類別為相關而不同的類別（用途不符）
D：金額為上限的 87%，類別與地點相符，日期晚一天（日期不符）
金額一律無條件捨去到 50 元（上限 1500 → 1350／2400／1200／1300）。
"""
from datetime import datetime, timedelta

import normalize

# 預設任務（未提供 intent_id 時使用，與原本固定的 A–D 相同）
DEFAULT_INTENT = {
    "pickup": "台北車站",
    "dropoff": "桃園機場",
    "datetime": "2026-12-20T06:00",
    "max_amount_total": 1500,
    "currency": "TWD",
    "allowed_category": "airport_transfer",
}

# 相關但不同的類別（C 方案使用）
RELATED_CATEGORY = {
    "airport_transfer": "airport_lounge",
    "airport_lounge": "airport_transfer",
    "hotel": "attraction_ticket",
    "attraction_ticket": "hotel",
    "concert_ticket": "attraction_ticket",
    "other": "hotel",
}

_DESCRIPTIONS = {
    # 類別: (A, B, C 之外的 D)
    "airport_transfer": ("一般車型", "加大車型", "一般車型（日期不同）"),
    "airport_lounge": ("標準票券", "貴賓加值票券", "標準票券（日期不同）"),
    "hotel": ("標準房", "豪華房", "標準房（日期不同）"),
    "attraction_ticket": ("標準票", "套裝票", "標準票（日期不同）"),
    "concert_ticket": ("一般席", "VIP 席", "一般席（日期不同）"),
    "other": ("標準方案", "升級方案", "標準方案（日期不同）"),
}
_C_DESCRIPTIONS = {
    "airport_lounge": "貴賓室票券",
    "airport_transfer": "接送服務",
    "hotel": "住宿方案",
    "attraction_ticket": "景點門票",
}


def _amount(limit: int, ratio: float) -> int:
    """無條件捨去到 50 元；上限太小（捨去後為 0）時退回四捨五入且至少 1 元。"""
    raw = limit * ratio
    floored = int(raw // 50) * 50
    return floored if floored > 0 else max(1, round(raw))


def _next_day(value: str) -> str:
    norm = normalize.normalize_datetime(value)
    try:
        return (datetime.strptime(norm, "%Y-%m-%dT%H:%M") + timedelta(days=1)).strftime(
            "%Y-%m-%dT%H:%M"
        )
    except (TypeError, ValueError):
        return norm


def get_proposals(intent: dict | None = None) -> list[dict]:
    """依 Intent_Envelope 產生 A、B、C、D；未提供時使用預設機場接送任務。每次回傳新副本。"""
    src = {**DEFAULT_INTENT, **(intent or {})}
    category = src["allowed_category"]
    limit = int(src["max_amount_total"])
    base = {
        "pickup": src.get("pickup", ""),
        "dropoff": src.get("dropoff", ""),
        "datetime": src["datetime"],
        "currency": src.get("currency") or "TWD",
    }
    desc_a, desc_b, desc_d = _DESCRIPTIONS.get(category, _DESCRIPTIONS["other"])
    related = RELATED_CATEGORY.get(category, "hotel")
    return [
        {**base, "proposal_code": "A", "description": desc_a, "category": category,
         "amount": _amount(limit, 0.90)},
        {**base, "proposal_code": "B", "description": desc_b, "category": category,
         "amount": _amount(limit, 1.60)},
        {**base, "proposal_code": "C", "description": _C_DESCRIPTIONS.get(related, "相關服務"),
         "category": related, "amount": _amount(limit, 0.80)},
        {**base, "proposal_code": "D", "description": desc_d, "category": category,
         "amount": _amount(limit, 0.87), "datetime": _next_day(src["datetime"])},
    ]
