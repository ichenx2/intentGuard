"""第三層查核類型分派表：check_type -> 查核函式。

新增說詞若使用既有 check_type，只需在 claim_rules 新增一列，不需改程式。
查核函式回傳 True（自有資料與說法矛盾）、False（未發現矛盾）、None（不需查核）。
"""
import sqlite3
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Callable, Optional

import config

EINVOICE_WINDOW_DAYS = 30

# check_target 只允許白名單內的資料表（避免把資料列內容直接組進 SQL）
_ACCOUNT_TABLES = {"gov_accounts", "licensed_broker_accounts"}
_USER_TABLES = {"installments"}


@dataclass
class CheckContext:
    conn: sqlite3.Connection
    user_id: str
    payee_account: str
    amount: int


@dataclass
class CheckResult:
    hit: Optional[bool]
    text: str


def _table_empty(ctx: CheckContext, row) -> bool:
    table = row["check_target"]
    if table not in _USER_TABLES:
        raise ValueError(f"table_empty 不支援的資料表：{table}")
    found = ctx.conn.execute(
        f"SELECT 1 FROM {table} WHERE user_id = ? LIMIT 1", (ctx.user_id,)
    ).fetchone()
    return found is None


def _account_absent(ctx: CheckContext, row) -> bool:
    table = row["check_target"]
    if table not in _ACCOUNT_TABLES:
        raise ValueError(f"account_not_in_list 不支援的資料表：{table}")
    found = ctx.conn.execute(
        f"SELECT 1 FROM {table} WHERE account = ? LIMIT 1", (ctx.payee_account,)
    ).fetchone()
    return found is None


def _no_einvoice_match(ctx: CheckContext, row) -> bool:
    today = date.fromisoformat(config.DEMO_TODAY)
    start = (today - timedelta(days=EINVOICE_WINDOW_DAYS)).isoformat()
    found = ctx.conn.execute(
        "SELECT 1 FROM einvoice_records WHERE user_id = ? AND amount = ?"
        " AND invoice_date >= ? AND invoice_date <= ? LIMIT 1",
        (ctx.user_id, ctx.amount, start, today.isoformat()),
    ).fetchone()
    return found is None


def _not_in_payees(ctx: CheckContext, row) -> bool:
    found = ctx.conn.execute(
        "SELECT 1 FROM payees WHERE account = ? LIMIT 1", (ctx.payee_account,)
    ).fetchone()
    return found is None


CHECKS: dict[str, Callable[[CheckContext, sqlite3.Row], Optional[bool]]] = {
    "none": lambda ctx, row: None,
    "table_empty": _table_empty,
    "account_not_in_list": _account_absent,
    "no_matching_einvoice": _no_einvoice_match,
    "not_in_payees": _not_in_payees,
}


def run_check(row, ctx: CheckContext) -> CheckResult:
    """依 claim_rules 資料列的 check_type 執行查核並回傳對應文字。"""
    hit = CHECKS[row["check_type"]](ctx, row)
    if hit is False:
        return CheckResult(False, row["check_miss_text"])
    return CheckResult(hit, row["check_hit_text"])
