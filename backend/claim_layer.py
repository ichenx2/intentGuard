"""第三層：由 claim_rules 資料列驅動，不含任何針對特定說詞的分支。"""
import sqlite3
from dataclasses import dataclass, field
from typing import Optional

from fastapi import HTTPException

from claim_checks import CheckContext, CheckResult, run_check
from schemas import Answer

MAX_EVIDENCE_LEN = 15


@dataclass
class ClaimLayerResult:
    claim_row: Optional[sqlite3.Row]
    evidence: list[str]
    knowledge: Optional[str]
    check_result: Optional[CheckResult] = None


def list_claims(conn: sqlite3.Connection, purpose: Optional[str] = None) -> list[dict]:
    """說法清單（供 GET /claims），依 sort_order 排序，可依 purpose 篩選。"""
    sql = "SELECT claim_key, option_text, purpose, knowledge_short, check_type, check_target FROM claim_rules"
    params: tuple = ()
    if purpose:
        sql += " WHERE purpose = ?"
        params = (purpose,)
    else:
        sql += " WHERE purpose != 'agent'"  # 第二幕 Agent 規則不列入人類說法清單
    sql += " ORDER BY sort_order, claim_key"
    return [dict(r) for r in conn.execute(sql, params)]


def get_claim_row(conn: sqlite3.Connection, answer: Answer) -> Optional[sqlite3.Row]:
    """取出 answer.claim 對應的資料列並驗證；未選說法回傳 None。不合法時 HTTP 422。"""
    if not answer.claim:
        return None
    row = conn.execute(
        "SELECT * FROM claim_rules WHERE claim_key = ?", (answer.claim,)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=422, detail=f"說法「{answer.claim}」不存在")
    if row["purpose"] != answer.purpose:
        raise HTTPException(
            status_code=422,
            detail=f"說法「{answer.claim}」不屬於所選的付款目的「{answer.purpose}」",
        )
    return row


def evaluate_claim(
    conn: sqlite3.Connection,
    answer: Answer,
    first_layer_evidence: list[str],
    user_id: str,
    payee_account: str,
    amount: int,
) -> ClaimLayerResult:
    """組成第三層 evidence 與 knowledge。"""
    row = get_claim_row(conn, answer)
    evidence = list(first_layer_evidence)
    check_result = None
    knowledge = None

    if row is not None:
        ctx = CheckContext(conn=conn, user_id=user_id, payee_account=payee_account, amount=amount)
        check_result = run_check(row, ctx)
        evidence += ["使用者選擇此說法", row["knowledge_short"], check_result.text]
        knowledge = row["knowledge_full"]
    else:
        evidence.append("未選擇任何說法")
        if answer.purpose == "shopping" and answer.follow_up_personal_account is True:
            evidence.append("對方要求轉個人帳戶")

    for item in evidence:
        if len(item) > MAX_EVIDENCE_LEN:
            raise ValueError(f"evidence 超過 {MAX_EVIDENCE_LEN} 字：{item}")
    return ClaimLayerResult(row, evidence, knowledge, check_result)
