"""Fallback_Store：每種 LLM 用途各一筆預先寫好的回應。

LLM 逾時、錯誤、輸出不合格、LLM_MODE=fallback 或缺少 Bedrock 變數時使用。
佔位符由規則算出的資料填入（fallback_ctx）。
"""
from typing import Any

INTENT_PARSE_FALLBACK: dict[str, Any] = {
    "intent_type": "airport_transfer",
    "pickup": "台北車站",
    "dropoff": "桃園機場",
    "datetime": "2026-12-20T06:00",
    "passengers": 4,
    "max_amount_total": 1500,
    "currency": "TWD",
    "allowed_category": "airport_transfer",
    "requires_approval_if": [
        "amount_exceeded",
        "datetime_changed",
        "location_changed",
        "merchant_changed",
    ],
}

QUESTION_END = "這筆轉帳是要做什麼？"

CONTEXT_QUESTION_HEAD = (
    "這是你第一次轉帳給這個帳戶，金額約為你平常單筆轉帳的 {multiple} 倍。"
)
CONTEXT_QUESTION_INVOICE = "你 {date} 在{merchant}有一筆 NT${amount} 的訂單。"

CLAIM_CHOSEN = "{knowledge_short}，這筆轉帳無法達成你說的目的，請先暫停。"
CLAIM_SHOPPING_PERSONAL = "對方要求轉到個人帳戶，建議先確認對方身分再轉帳。"
CLAIM_DEFAULT = "這是金額偏高的新收款人轉帳，建議確認用途後再轉。"


def _fmt_multiple(value: Any) -> str:
    try:
        return f"{float(value):.1f}"
    except (TypeError, ValueError):
        return str(value)


def _fmt_amount(value: Any) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return str(value)


_KEYWORD_CATEGORIES = (
    (("演唱會", "演唱会", "concert"), "concert_ticket"),
    (("景點", "景点", "門票", "门票"), "attraction_ticket"),
    (("飯店", "饭店", "住宿", "訂房", "民宿", "hotel"), "hotel"),
)
_PLACES = ("台北", "台中", "台南", "高雄", "花蓮", "墾丁", "宜蘭", "新竹", "嘉義")


def _keyword_envelope(text: str) -> dict | None:
    """離線時的簡單規則解析：僅處理飯店、景點門票、演唱會；其他文字回傳 None。"""
    import re

    lowered = text.lower()
    category = next(
        (cat for words, cat in _KEYWORD_CATEGORIES if any(w in lowered for w in words)), None
    )
    if category is None:
        return None
    base = INTENT_PARSE_FALLBACK
    place = next((p for p in _PLACES if p in text), "台北")
    year = base["datetime"][:4]
    month, day, hour = 12, 20, 15
    m = re.search(r"(\d{1,2})\s*[/月]\s*(\d{1,2})", text)
    if m and 1 <= int(m.group(1)) <= 12 and 1 <= int(m.group(2)) <= 31:
        month, day = int(m.group(1)), int(m.group(2))
    h = re.search(r"(\d{1,2})\s*[點点時:]", text)
    if h and int(h.group(1)) < 24:
        hour = int(h.group(1))
        if any(w in text for w in ("下午", "晚上")) and hour < 12:
            hour += 12
    amount = 5000
    a = re.search(r"([\d,]+)\s*元", text)
    if a and a.group(1).replace(",", "").isdigit() and int(a.group(1).replace(",", "")) > 0:
        amount = int(a.group(1).replace(",", ""))
    p = re.search(r"(\d+)\s*(?:個人|人|位)", text)
    passengers = int(p.group(1)) if p and int(p.group(1)) > 0 else 1
    try:
        from datetime import datetime as _dt

        dt = _dt(int(year), month, day, hour, 0).strftime("%Y-%m-%dT%H:%M")
    except ValueError:
        dt = base["datetime"]
    return {
        "intent_type": category,
        "pickup": place,
        "dropoff": place,
        "datetime": dt,
        "passengers": passengers,
        "max_amount_total": amount,
        "currency": "TWD",
        "allowed_category": category,
        "requires_approval_if": list(base["requires_approval_if"]),
    }


def intent_parse(ctx: dict | None = None) -> dict:
    """預設回傳 Requirement 4.3 的 Intent_Envelope（每次回傳新副本）；
    文字含飯店、景點門票、演唱會關鍵字時改用簡單規則解析。"""
    text = (ctx or {}).get("text")
    if isinstance(text, str):
        parsed = _keyword_envelope(text)
        if parsed is not None:
            return parsed
    data = dict(INTENT_PARSE_FALLBACK)
    data["requires_approval_if"] = list(INTENT_PARSE_FALLBACK["requires_approval_if"])
    return data


def context_question(ctx: dict | None = None) -> str:
    """ctx: multiple, 以及選填的 invoice_date(mm/dd)、merchant、invoice_amount。

    沒有電子發票紀錄（缺 merchant 或 invoice_date）時省略第二句。
    """
    ctx = ctx or {}
    text = CONTEXT_QUESTION_HEAD.format(multiple=_fmt_multiple(ctx.get("multiple", "")))
    if ctx.get("merchant") and ctx.get("invoice_date"):
        text += CONTEXT_QUESTION_INVOICE.format(
            date=ctx["invoice_date"],
            merchant=ctx["merchant"],
            amount=_fmt_amount(ctx.get("invoice_amount", "")),
        )
    return text + QUESTION_END


def claim_explanation(ctx: dict | None = None) -> str:
    """ctx: knowledge_short（選了說法時）、purpose、follow_up_personal_account。"""
    ctx = ctx or {}
    if ctx.get("knowledge_short"):
        return CLAIM_CHOSEN.format(knowledge_short=ctx["knowledge_short"])
    if ctx.get("purpose") == "shopping" and ctx.get("follow_up_personal_account") is True:
        return CLAIM_SHOPPING_PERSONAL
    return CLAIM_DEFAULT


def get_fallback(purpose: str, ctx: dict | None = None) -> Any:
    if purpose == "intent_parse":
        return intent_parse(ctx)
    if purpose == "context_question":
        return context_question(ctx)
    if purpose == "claim_explanation":
        return claim_explanation(ctx)
    raise ValueError(f"未知的 LLM 用途：{purpose}")
