"""第一層：Silent_Inference_Layer。純規則，不呼叫 LLM。"""
import calendar
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

import config
import db

FRIEND_SMALL_LIMIT = 2000
FIXED_MIN_ROWS = 2


@dataclass
class SilentResult:
    new_payee: bool
    typical_amount: float
    multiple: float  # 判斷用未四捨五入值；顯示四捨五入至 1 位小數
    inferred_purpose: Optional[str]
    escalate: bool
    evidence: list[str] = field(default_factory=list)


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


def infer(user_id: str, payee_account: str, amount: float) -> SilentResult:
    today = date.fromisoformat(config.DEMO_TODAY)
    with db.connect() as conn:
        payee = conn.execute(
            "SELECT * FROM payees WHERE account=?", (payee_account,)
        ).fetchone()
        in_history = conn.execute(
            "SELECT 1 FROM transfers WHERE user_id=? AND payee_account=? "
            "AND transfer_date >= ? AND transfer_date < ? LIMIT 1",
            (user_id, payee_account, *_window(today)),
        ).fetchone()
        new_payee = payee is None and in_history is None
        typical, multiple = typical_amount_and_multiple(conn, user_id, amount)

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

    escalate = new_payee and inferred is None and multiple >= config.ESCALATE_MULTIPLE

    if inferred is None:
        if new_payee:
            evidence = ["新收款人", f"金額為平時 {multiple:.1f} 倍", "無合理用途"]
        else:
            evidence = ["已知收款人"]

    assert all(len(e) <= 15 for e in evidence)
    return SilentResult(
        new_payee=new_payee,
        typical_amount=typical,
        multiple=multiple,
        inferred_purpose=inferred,
        escalate=escalate,
        evidence=evidence,
    )
