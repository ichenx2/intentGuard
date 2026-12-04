"""第一層：Silent_Inference_Layer。純規則，不呼叫 LLM。"""
import calendar
import math
from dataclasses import dataclass, field
from datetime import date, timedelta
import json
from typing import Optional

import config
import db

FRIEND_SMALL_LIMIT = 2000
FIXED_MIN_ROWS = 2
NEW_PAYEE_DAYS = 30  # 新收款人：第一次轉帳給該帳戶在 30 天內（含本筆）
ACCUMULATE_DAYS = 14  # 設計參數：累積加碼的觀察天數（無官方天數）

# 同業照會態樣代碼（取自《存款帳戶及其疑似不法或顯屬異常交易管理辦法》第二類態樣）
PATTERN_TEXT = {
    "dormant_reactivated": "久未往來後近期突然活躍",
    "small_test_transactions": "多筆小額轉出入，近似測試",
    "reported_by_fi_or_public": "經金融機構或民眾通知疑似不法",
    "frequent_designated_accounts": "短期頻繁設定約定帳號",
    "phone_matches_alert_account": "留存手機與警示帳戶開戶人相同",
    "police_listed": "屬警察機關所列疑涉詐騙帳戶",
}


@dataclass
class SilentResult:
    new_payee: bool
    typical_amount: float
    multiple: float  # 僅供第二層問句顯示：本筆金額 / 平時平均，不參與判斷
    inferred_purpose: Optional[str]
    escalate: bool
    amount_p90: float = 0.0  # 金額訊號門檻（P90，或紀錄不足時的保守預設值）
    amount_hit: bool = False
    amount_fallback: bool = False  # True 表示紀錄不足，門檻為保守預設值
    evidence: list[str] = field(default_factory=list)
    signals: list[dict] = field(default_factory=list)
    escalate_reasons: list[str] = field(default_factory=list)  # 讓系統開口的訊號 key


def _months_back(d: date, months: int) -> date:
    idx = d.year * 12 + (d.month - 1) - months
    year, month = divmod(idx, 12)
    month += 1
    day = min(d.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _window(today: date) -> tuple[str, str]:
    """回傳 (起日含, 迄日不含) ISO 字串。"""
    return _months_back(today, 3).isoformat(), today.isoformat()


def typical_amount_and_multiple(conn, user_id: str, amount: float) -> tuple[float, float]:
    today = date.fromisoformat(config.DEMO_TODAY)
    start, end = _window(today)
    row = conn.execute(
        "SELECT AVG(amount) AS avg_amount, COUNT(*) AS n FROM transfers "
        "WHERE user_id=? AND transfer_date >= ? AND transfer_date < ?",
        (user_id, start, end),
    ).fetchone()
    if not row["n"]:
        return 0.0, 0.0
    typical = float(row["avg_amount"])
    return typical, (amount / typical if typical > 0 else 0.0)


def amount_threshold(conn, user_id: str) -> tuple[float, bool]:
    """回傳 (門檻, 是否為保守預設值)。nearest-rank 法 P90；紀錄不足 5 筆用預設值。"""
    today = date.fromisoformat(config.DEMO_TODAY)
    start, end = _window(today)
    # 規格 1.1：排除固定轉帳（同收款人帳號、同金額、窗口內 >= 2 筆），以一般轉帳計算
    rows = conn.execute(
        "SELECT t.amount FROM transfers t WHERE t.user_id=? AND t.transfer_date >= ? AND t.transfer_date < ? "
        "AND (SELECT COUNT(*) FROM transfers u WHERE u.user_id=t.user_id AND u.payee_account=t.payee_account "
        "AND u.amount=t.amount AND u.transfer_date >= ? AND u.transfer_date < ?) < 2 "
        "ORDER BY t.amount",
        (user_id, start, end, start, end),
    ).fetchall()
    if len(rows) < config.AMOUNT_MIN_HISTORY:
        return float(config.AMOUNT_FALLBACK), True
    rank = math.ceil(config.AMOUNT_PERCENTILE / 100 * len(rows))
    return float(rows[rank - 1]["amount"]), False


def _fixed_transfer_purpose(conn, user_id: str, payee, amount: float, today: date):
    rows = conn.execute(
        "SELECT transfer_date FROM transfers "
        "WHERE user_id=? AND payee_account=? AND amount=?",
        (user_id, payee["account"], amount),
    ).fetchall()
    same_day = [
        r for r in rows if date.fromisoformat(r["transfer_date"]).day == today.day
    ]
    if len(same_day) >= FIXED_MIN_ROWS and payee["purpose_label"]:
        return payee["purpose_label"]
    return None


def _payee_intel(conn, account: str) -> list[str]:
    row = conn.execute(
        "SELECT suspicious_patterns FROM payee_account_intel WHERE account=?", (account,)
    ).fetchone()
    if row is None:
        return []
    try:
        return [p for p in json.loads(row["suspicious_patterns"] or "[]") if isinstance(p, str)]
    except ValueError:
        return []


def _accumulation(conn, user_id: str, account: str, amount: float, today: date):
    """14 天內已轉給同一收款人，且本筆金額大於前一筆。回傳 (命中, 事實文字)。"""
    start = (today - timedelta(days=ACCUMULATE_DAYS)).isoformat()
    prev = conn.execute(
        "SELECT amount FROM transfers WHERE user_id=? AND payee_account=? "
        "AND transfer_date >= ? AND transfer_date <= ? "
        "ORDER BY transfer_date DESC, id DESC LIMIT 1",
        (user_id, account, start, today.isoformat()),
    ).fetchone()
    if prev is None:
        return False, f"{ACCUMULATE_DAYS} 天內無轉給此收款人的紀錄"
    if amount > prev["amount"]:
        return True, f"前一筆 {prev['amount']:,}，本筆 {int(amount):,}，金額增加"
    return False, f"前一筆 {prev['amount']:,}，本筆未增加"


def infer(
    user_id: str,
    payee_account: str,
    amount: float,
    session_signals: Optional[dict] = None,
) -> SilentResult:
    sess = session_signals or {}
    on_call = bool(sess.get("on_call", False))
    screen_sharing = bool(sess.get("screen_sharing", False))
    today = date.fromisoformat(config.DEMO_TODAY)
    with db.connect() as conn:
        payee = conn.execute(
            "SELECT * FROM payees WHERE account=?", (payee_account,)
        ).fetchone()
        first = conn.execute(
            "SELECT MIN(transfer_date) AS d FROM transfers WHERE user_id=? AND payee_account=?",
            (user_id, payee_account),
        ).fetchone()["d"]
        cutoff = (today - timedelta(days=NEW_PAYEE_DAYS)).isoformat()
        new_payee = payee is None and (first is None or first >= cutoff)
        # 同業照會僅在「有辨識詐欺之必要」時發動（打詐條例）：首次往來帳戶才向受款行照會
        queried = new_payee
        patterns = _payee_intel(conn, payee_account) if queried else []
        acc_hit, acc_fact = _accumulation(conn, user_id, payee_account, amount, today)
        typical, multiple = typical_amount_and_multiple(conn, user_id, amount)
        p90, p90_fallback = amount_threshold(conn, user_id)

        inferred = None
        evidence: list[str] = []
        if payee is not None:
            fixed = _fixed_transfer_purpose(conn, user_id, payee, amount, today)
            if fixed:
                inferred = fixed
                evidence = ["固定日期固定金額", f"推論用途：{fixed}"]
            elif payee["category"] == "friend" and amount <= FRIEND_SMALL_LIMIT:
                inferred = payee["purpose_label"] or "朋友轉帳"
                evidence = ["朋友小額轉帳", f"推論用途：{inferred}"]

    amount_hit = amount > p90
    signals = [
        {
            "key": "amount", "name": "金額", "hit": amount_hit,
            "fact": (
                f"近 3 個月一般轉帳紀錄不足，以保守門檻 NT${p90:,.0f} 判斷"
                if p90_fallback
                else f"平常 9 成一般轉帳在 NT${p90:,.0f} 以下（不含房租等固定轉帳）"
            ),
            "evidence": "高於平常 9 成轉帳",
        },
        {
            "key": "payee_risk", "name": "收款帳戶風險", "hit": bool(patterns),
            "fact": (
                "受款行回覆：" + "；".join(PATTERN_TEXT.get(p, p) for p in patterns)
                if patterns
                else "受款行回覆：無異常紀錄" if queried
                else "未照會：非首次往來帳戶"
            ),
            "evidence": "受款行照會：收款帳戶異常",
            "patterns": patterns,
        },
        {
            "key": "session", "name": "轉帳當下狀態", "hit": on_call or screen_sharing,
            "fact": (
                "轉帳時偵測到螢幕分享" if screen_sharing
                else "轉帳時正在通話" if on_call else "未偵測到通話或螢幕分享"
            ),
            "evidence": "偵測到螢幕分享" if screen_sharing else "轉帳時正在通話",
        },
        {
            "key": "accumulate", "name": "累積加碼", "hit": acc_hit,
            "fact": acc_fact, "evidence": "短期內再次加碼",
        },
    ]
    reasons = [x["key"] for x in signals if x["hit"]]
    escalate = new_payee and inferred is None and bool(reasons)
    if not escalate:
        reasons = []

    if inferred is None:
        if new_payee:
            evidence = ["新收款人"]
            evidence += [x["evidence"] for x in signals if x["hit"]]
            evidence.append("無合理用途")
        else:
            evidence = ["已知收款人"]

    assert all(len(e) <= 15 for e in evidence)
    return SilentResult(
        new_payee=new_payee,
        typical_amount=typical,
        multiple=multiple,
        amount_p90=p90,
        amount_hit=amount_hit,
        amount_fallback=p90_fallback,
        inferred_purpose=inferred,
        escalate=escalate,
        evidence=evidence,
        signals=[{k: v for k, v in x.items() if k != "evidence"} for x in signals],
        escalate_reasons=reasons,
    )
