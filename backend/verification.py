"""Verification_Engine：verification_logs 的紀錄寫入層。

僅包含紀錄的新增、更新、讀取與 LLM 呼叫保護；verify / analyze_context / reauthorize
流程由後續任務實作。人類轉帳三層共用同一筆紀錄（每筆 id 唯一、自動遞增）。
"""
import json
from datetime import datetime, timedelta
from typing import Any

from fastapi import HTTPException

import claim_layer
import config
import db
import fallback_store
import llm_client
import rules
import normalize
import silent_layer
from llm_client import LLMResult
from schemas import IntentMatch, TraceStep, VerificationResponse, VerifyRequest

MAX_LLM_CALLS = 2

# 以 JSON 儲存的欄位：對外名稱 -> 資料表欄位
_JSON_FIELDS = {
    "request": "request_json",
    "intent": "intent_json",
    "intent_match": "intent_match_json",
    "evidence": "evidence_json",
}
_PLAIN_FIELDS = (
    "scenario", "source", "decision", "risk_level", "recommended_action",
    "llm_source", "llm_calls", "multiple", "typical_amount", "context_question",
    "purpose", "follow_up_personal_account", "claim", "knowledge", "conclusion",
    "block_reason", "proposal_code", "parent_verification_id",
    "user_action", "postponed_until", "cancelled_at", "override_at", "confirm_statement",
)
_UPDATABLE = set(_JSON_FIELDS) | set(_PLAIN_FIELDS)


def aggregate_llm_source(current: str | None, new: str) -> str:
    """none + X -> X；相同 -> 相同；bedrock 與 fallback 混用 -> fallback。"""
    if current in (None, "none"):
        return new
    if new in (None, "none"):
        return current
    return current if current == new else "fallback"


def _encode(name: str, value: Any) -> Any:
    if name in _JSON_FIELDS:
        return None if value is None else json.dumps(value, ensure_ascii=False)
    if name == "follow_up_personal_account" and value is not None:
        return int(bool(value))
    return value


def _decode_row(row) -> dict:
    d = dict(row)
    for name, col in _JSON_FIELDS.items():
        raw = d.pop(col, None)
        d[name] = json.loads(raw) if raw else None
    if d.get("follow_up_personal_account") is not None:
        d["follow_up_personal_account"] = bool(d["follow_up_personal_account"])
    return d


def insert_log(
    *,
    scenario: str,
    source: str,
    request: dict,
    decision: str,
    risk_level: str,
    intent_match: dict | None = None,
    evidence: list | None = None,
    recommended_action: str = "",
    intent: dict | None = None,
    llm_source: str = "none",
    llm_calls: int = 0,
    **extra: Any,
) -> int:
    """新增一筆紀錄並回傳其 id。extra 可含 multiple、typical_amount、context_question、
    purpose、claim、knowledge、conclusion、block_reason、proposal_code、
    parent_verification_id 等欄位。"""
    unknown = set(extra) - _UPDATABLE
    if unknown:
        raise ValueError(f"未知的紀錄欄位：{', '.join(sorted(unknown))}")
    values: dict[str, Any] = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "scenario": scenario,
        "source": source,
        "request_json": json.dumps(request, ensure_ascii=False),
        "intent_json": _encode("intent", intent),
        "decision": decision,
        "risk_level": risk_level,
        "intent_match_json": json.dumps(intent_match or {}, ensure_ascii=False),
        "evidence_json": json.dumps(evidence or [], ensure_ascii=False),
        "recommended_action": recommended_action,
        "llm_source": llm_source,
        "llm_calls": llm_calls,
    }
    for name, value in extra.items():
        values[_JSON_FIELDS.get(name, name)] = _encode(name, value)
    cols = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    with db.connect() as conn:
        cur = conn.execute(
            f"INSERT INTO verification_logs ({cols}) VALUES ({marks})",
            list(values.values()),
        )
        return int(cur.lastrowid)


def update_log(log_id: int, **fields: Any) -> None:
    """更新既有紀錄的指定欄位（JSON 欄位傳入 Python 物件即可）。"""
    if not fields:
        return
    unknown = set(fields) - _UPDATABLE
    if unknown:
        raise ValueError(f"未知的紀錄欄位：{', '.join(sorted(unknown))}")
    sets = ", ".join(f"{_JSON_FIELDS.get(k, k)} = ?" for k in fields)
    params = [_encode(k, v) for k, v in fields.items()] + [log_id]
    with db.connect() as conn:
        cur = conn.execute(f"UPDATE verification_logs SET {sets} WHERE id = ?", params)
        if cur.rowcount == 0:
            raise KeyError(f"找不到驗證紀錄：{log_id}")


def get_log(log_id: int) -> dict | None:
    """回傳紀錄 dict（JSON 欄位已解碼為 request、intent、intent_match、evidence）；不存在回 None。"""
    with db.connect() as conn:
        row = conn.execute(
            "SELECT * FROM verification_logs WHERE id = ?", (log_id,)
        ).fetchone()
    return _decode_row(row) if row else None


# ------------------------------------------------------------------ trace
# 以下僅組裝 Demo 幕後解說資料，不參與任何決策。
def _decision_step(result) -> TraceStep:
    return TraceStep(
        step="decision",
        title="規則引擎決策",
        status=result.decision,
        details={
            "decision": result.decision,
            "risk_level": result.risk_level,
            "decided_by": "rules",
        },
    )


def _silent_step(silent) -> TraceStep:
    return TraceStep(
        step="silent",
        title="第一層 靜默意圖推論",
        status="escalate" if silent.escalate else "pass",
        details={
            "new_payee": silent.new_payee,
            "payee_known": not silent.new_payee,
            "typical_amount": round(silent.typical_amount, 1),
            "multiple": round(silent.multiple, 1),
            "amount_p90": round(silent.amount_p90),
            "amount_hit": silent.amount_hit,
            "amount_fallback": silent.amount_fallback,
            "inferred_purpose": silent.inferred_purpose,
            "escalate": silent.escalate,
            "signals": silent.signals,
            "escalate_reasons": silent.escalate_reasons,
        },
    )


def _claim_step(layer, answer) -> TraceStep:
    row = layer.claim_row
    check = layer.check_result
    return TraceStep(
        step="claim",
        title="第三層 說詞驗證",
        status="hit" if (check is not None and check.hit) else ("none" if row is None else "miss"),
        details={
            "claim_key": row["claim_key"] if row is not None else None,
            "option_text": row["option_text"] if row is not None else None,
            "knowledge_short": row["knowledge_short"] if row is not None else None,
            "check_type": row["check_type"] if row is not None else None,
            "check_target": row["check_target"] if row is not None else None,
            "check_result_text": check.text if check is not None else None,
            "hit": check.hit if check is not None else None,
        },
    )


def _agent_checks_step(intent: dict, tx: VerifyRequest, remaining: float, exception: bool) -> TraceStep:
    """依 rules.decide_agent 的檢查順序列出各項檢查結果（僅供顯示）。"""
    requires = list(intent.get("requires_approval_if") or [])
    checks = [
        {
            "name": "category",
            "expected": intent["allowed_category"],
            "actual": tx.category,
            "passed": tx.category == intent["allowed_category"],
        }
    ]
    if "datetime_changed" in requires:
        exp = normalize.normalize_datetime(intent["datetime"])
        act = normalize.normalize_datetime(tx.datetime)
        checks.append({"name": "datetime", "expected": exp, "actual": act, "passed": exp == act})
    if "location_changed" in requires:
        exp = [normalize.normalize_place(intent["pickup"]), normalize.normalize_place(intent["dropoff"])]
        act = [normalize.normalize_place(tx.pickup), normalize.normalize_place(tx.dropoff)]
        checks.append({"name": "location", "expected": exp, "actual": act, "passed": exp == act})
    if "amount_exceeded" in requires:
        checks.append(
            {
                "name": "amount",
                "expected": f"<= {remaining}",
                "actual": tx.amount,
                "passed": tx.amount <= remaining
                or bool(exception and tx.amount > remaining * (1 + config.BUDGET_TOLERANCE)),
            }
        )
    first_fail = next((c["name"] for c in checks if not c["passed"]), None)
    return TraceStep(
        step="agent_checks",
        title="Agent 授權範圍檢查",
        status="fail" if first_fail else "pass",
        details={"checks": checks, "first_failed": first_fail},
    )


def _verify_human_first_layer(request) -> VerificationResponse:
    """人類轉帳第一層：靜默推論 + 規則決策，不呼叫 LLM。"""
    silent = silent_layer.infer(
        request.user_id,
        request.payee_account,
        request.amount,
        request.session_signals.model_dump() if request.session_signals else None,
    )
    result = rules.decide_silent(silent)
    log_id = insert_log(
        scenario=request.scenario,
        source="human",
        request=request.model_dump(),
        decision=result.decision,
        risk_level=result.risk_level,
        intent_match=result.intent_match,
        evidence=result.evidence,
        recommended_action=result.recommended_action,
        llm_source="none",
        llm_calls=0,
        multiple=round(silent.multiple, 1),
        typical_amount=silent.typical_amount,
    )
    return VerificationResponse(
        verification_id=log_id,
        decision=result.decision,
        risk_level=result.risk_level,
        intent_match=IntentMatch(**result.intent_match),
        evidence=result.evidence,
        recommended_action=result.recommended_action,
        llm_source="none",
        next_step=result.next_step,
        trace=[_silent_step(silent), _decision_step(result)],
    )


PURPOSE_OPTIONS = [
    {"key": "shopping", "label": "購物付款"},
    {"key": "repay_known_person", "label": "還錢或轉給認識的人"},
    {"key": "investment", "label": "投資"},
    {"key": "follow_official_instruction", "label": "依照客服、銀行或官方人員指示處理帳戶問題"},
    {"key": "other", "label": "其他"},
]
FOLLOW_UP = {
    "applies_to": "shopping",
    "question": "對方是否要求你轉到個人帳戶？",
    "options": [{"key": True, "label": "是"}, {"key": False, "label": "否"}],
}
NONE_OF_ABOVE_LABEL = "都不是"

CONTEXT_SYSTEM = (
    "你是銀行轉帳確認助理。請用繁體中文寫一段問題開頭，說明這是第一次轉帳給此帳戶、"
    "若要提及金額，請寫「此金額高於您近三個月九成的一般轉帳」（不要說「幾倍」），只可提到使用者資料中明列的命中訊號與消費，不得提到未列出的資料。"
    "最多兩句、全文約 60 字以內。以「您」稱呼使用者，用語正式專業如銀行通知，語氣尊重中性，不暗示使用者被騙，不要使用「詐騙」一詞，"
    "最後以「請問這筆轉帳的用途為何？」結尾。只輸出問題純文字。"
)
CLAIM_SYSTEM = "請用繁體中文只寫一句話結論，說明這筆轉帳的判斷與建議；以「您」稱呼使用者，用語正式如銀行通知。只輸出該句純文字。"

ACTION_DELAY_MINUTES = 30


def _is_pending(log: dict) -> bool:
    """待確認：人類轉帳第一層已升級（review/medium），且尚未完成第三層。"""
    return (
        log["source"] == "human"
        and log["decision"] == "review"
        and log["risk_level"] == "medium"
        and log["purpose"] is None
    )


def _require_pending(verification_id: int) -> dict:
    log = get_log(verification_id)
    if log is None:
        raise HTTPException(status_code=404, detail="找不到此驗證紀錄")
    if not _is_pending(log):
        raise HTTPException(status_code=409, detail="此筆驗證不在待確認狀態")
    return log


def analyze_context(verification_id: int) -> dict:
    """第二層：產生問題開頭（LLM 1 次，失敗用 fallback），其餘選項由程式固定。"""
    log = _require_pending(verification_id)
    req = log["request"]
    with db.connect() as conn:
        inv = conn.execute(
            "SELECT merchant, amount, invoice_date FROM einvoice_records"
            " WHERE user_id = ? AND invoice_date <= ?"
            " ORDER BY invoice_date DESC LIMIT 1",
            (req["user_id"], config.DEMO_TODAY),
        ).fetchone()
    hits = log.get("evidence") or []
    # 只在與本次轉帳相關時才提發票：收款帳戶無可疑態樣、且轉帳時正在通話（疑似解除分期）
    use_invoice = inv is not None and "受款行照會：收款帳戶異常" not in hits and "轉帳時正在通話" in hits
    ctx: dict[str, Any] = {"multiple": log["multiple"], "amount": req["amount"]}
    user_lines = [
        f"本次轉帳金額：NT${req['amount']:,}",
    ] + [f"命中訊號：{h}" for h in hits if h not in ("新收款人", "無合理用途")]
    if use_invoice:
        d = datetime.fromisoformat(inv["invoice_date"])
        ctx.update(
            invoice_date=f"{d.month:02d}/{d.day:02d}",
            merchant=inv["merchant"],
            invoice_amount=inv["amount"],
        )
        user_lines.append(
            f"最近一筆電子發票消費：{ctx['invoice_date']} 在{inv['merchant']} NT${inv['amount']:,}"
        )
    result = call_llm_guarded(
        verification_id, "context_question", CONTEXT_SYSTEM, "\n".join(user_lines), ctx
    )
    question = result.text
    update_log(verification_id, context_question=question)
    updated = get_log(verification_id)
    return {
        "verification_id": verification_id,
        "question": question,
        "purpose_options": PURPOSE_OPTIONS,
        "follow_up": FOLLOW_UP,
        "none_of_above_label": NONE_OF_ABOVE_LABEL,
        "llm_source": updated["llm_source"],
        "invoice": (
            {"date": ctx["invoice_date"], "merchant": ctx["merchant"], "amount": ctx["invoice_amount"]}
            if use_invoice
            else None
        ),
        "trace": [
            TraceStep(
                step="context",
                title="第二層 目的確認",
                status=result.source,
                details={
                    "model_id": result.model_id,
                    "llm_source": result.source,
                    "latency_ms": result.latency_ms,
                    "question": question,
                },
            )
        ],
    }


def _verify_human_claim_layer(request: VerifyRequest) -> VerificationResponse:
    """第三層：claim_rules 查核 + 規則決策 + LLM 一句話結論，更新同一筆紀錄。"""
    log = _require_pending(request.verification_id)
    answer = request.answer
    req = log["request"]
    with db.connect() as conn:
        layer = claim_layer.evaluate_claim(
            conn, answer, log["evidence"] or [], req["user_id"],
            req["payee_account"], req["amount"],
        )
    result = rules.decide_claim(answer, layer.claim_row, layer.check_result)

    knowledge_short = layer.claim_row["knowledge_short"] if layer.claim_row is not None else None
    ctx = {
        "knowledge_short": knowledge_short,
        "purpose": answer.purpose,
        "follow_up_personal_account": answer.follow_up_personal_account,
    }
    user = (
        f"使用者回答：付款目的={answer.purpose}，說法={answer.claim or '無'}\n"
        f"系統已決定 decision={result.decision}\n"
        f"系統 evidence：{'、'.join(layer.evidence)}"
    )
    llm = call_llm_guarded(request.verification_id, "claim_explanation", CLAIM_SYSTEM, user, ctx)
    conclusion = llm.text

    update_log(
        request.verification_id,
        decision=result.decision,
        risk_level=result.risk_level,
        intent_match=result.intent_match,
        evidence=layer.evidence,
        recommended_action=result.recommended_action,
        purpose=answer.purpose,
        follow_up_personal_account=answer.follow_up_personal_account,
        claim=answer.claim,
        knowledge=layer.knowledge,
        conclusion=conclusion,
    )
    final = get_log(request.verification_id)
    return VerificationResponse(
        verification_id=request.verification_id,
        decision=result.decision,
        risk_level=result.risk_level,
        intent_match=IntentMatch(**result.intent_match),
        evidence=layer.evidence,
        knowledge=layer.knowledge,
        recommended_action=result.recommended_action,
        llm_source=final["llm_source"],
        next_step="done",
        conclusion=conclusion,
        trace=[_claim_step(layer, answer), _decision_step(result)],
    )


INTENT_SYSTEM = (
    "請把使用者的接送任務解析成 JSON，欄位為 intent_type、pickup、dropoff、datetime、"
    "passengers、max_amount_total、currency、allowed_category、requires_approval_if"
    "（只能包含 amount_exceeded、datetime_changed、location_changed、merchant_changed）。"
    "接送任務的 intent_type 只能是 airport_transfer（不得使用 book_transfer 或其他值）；"
    "allowed_category 只能是 airport_transfer、airport_lounge、hotel、concert_ticket、attraction_ticket、other 之一；"
    "訂飯店用 hotel、買演唱會門票用 concert_ticket、景點門票用 attraction_ticket（此時 intent_type 與 allowed_category 相同，pickup、dropoff 填地點）；"
    "datetime 格式必須為 YYYY-MM-DDTHH:MM（例如 2026-12-20T06:00，不含秒數與時區）；"
    "pickup、dropoff 使用繁體中文標準地名（例如 台北車站、桃園機場）。"
    "只輸出 JSON。"
)


def parse_intent(text: str) -> dict:
    """呼叫 LLM_Client intent_parse（無驗證紀錄，直接呼叫）。"""
    result = llm_client.call_llm("intent_parse", INTENT_SYSTEM, text, {"text": text})
    return {"envelope": result.data, "llm_source": result.source}


def create_intent(envelope: dict) -> int:
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO intents (envelope_json, approved, created_at) VALUES (?, 0, ?)",
            (
                json.dumps(envelope, ensure_ascii=False),
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
        return int(cur.lastrowid)


def approve_intent(intent_id: int) -> dict:
    with db.connect() as conn:
        cur = conn.execute("UPDATE intents SET approved = 1 WHERE id = ?", (intent_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="找不到此 Intent")
    return {"intent_id": intent_id, "approved": True}


def _load_intent(intent_id: int) -> dict | None:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT envelope_json FROM intents WHERE id = ?", (intent_id,)
        ).fetchone()
    return json.loads(row["envelope_json"]) if row else None


def _executed_amount(intent_id: int) -> int:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM agent_payments"
            " WHERE intent_id = ? AND status = 'executed'",
            (intent_id,),
        ).fetchone()
    return int(row["total"])


def _has_exception(intent_id: int, proposal_code: str) -> bool:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM one_time_exceptions WHERE intent_id = ? AND proposal_code = ?",
            (intent_id, proposal_code),
        ).fetchone()
    return row is not None


def _verify_agent(request: VerifyRequest) -> VerificationResponse:
    intent = _load_intent(request.intent_id)
    if intent is None:
        raise HTTPException(status_code=404, detail="找不到此 Intent")
    remaining = intent["max_amount_total"] - _executed_amount(request.intent_id)
    exception = _has_exception(request.intent_id, request.proposal_code)
    result = rules.decide_agent(intent, request, remaining, exception)
    reauthorizable = result.block_reason == "over_budget"
    log_id = insert_log(
        scenario=request.scenario,
        source="agent",
        request=request.model_dump(),
        decision=result.decision,
        risk_level=result.risk_level,
        intent_match=result.intent_match,
        evidence=result.evidence,
        recommended_action=result.recommended_action,
        intent=intent,
        llm_source="none",
        llm_calls=0,
        block_reason=result.block_reason,
        proposal_code=request.proposal_code,
    )
    return VerificationResponse(
        verification_id=log_id,
        decision=result.decision,
        risk_level=result.risk_level,
        intent_match=IntentMatch(**result.intent_match),
        evidence=result.evidence,
        recommended_action=result.recommended_action,
        llm_source="none",
        next_step="done",
        reauthorizable=reauthorizable,
        trace=[
            TraceStep(step="envelope", title="意圖封套", status="approved", details=dict(intent)),
            _agent_checks_step(intent, request, remaining, exception),
            _decision_step(result),
        ],
    )


def pay_proposal(verification_id: int) -> dict:
    """候選方案全部驗證完後，付款通過驗證的方案。方案互相替代，同一 Intent 只能有一筆已執行付款。"""
    log = get_log(verification_id)
    if log is None:
        raise HTTPException(status_code=404, detail="找不到此驗證紀錄")
    if log["source"] != "agent" or log["decision"] != "allow":
        raise HTTPException(status_code=409, detail="只有通過驗證的方案可以付款")
    req = log["request"]
    intent_id = req["intent_id"]
    intent = _load_intent(intent_id)
    if intent is None:
        raise HTTPException(status_code=404, detail="找不到對應的 Intent")
    executed = _executed_amount(intent_id)
    if executed > 0:
        raise HTTPException(status_code=409, detail="此任務已有付款，候選方案只能擇一")
    if req["amount"] > intent["max_amount_total"]:
        raise HTTPException(status_code=409, detail="金額超出預算")
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO agent_payments (intent_id, proposal_code, amount, status)"
            " VALUES (?, ?, ?, 'executed')",
            (intent_id, req["proposal_code"], req["amount"]),
        )
    return {
        "intent_id": intent_id,
        "proposal_code": req["proposal_code"],
        "amount": req["amount"],
        "status": "executed",
        "executed_amount": _executed_amount(intent_id),
    }


def reauthorize(verification_id: int) -> VerificationResponse:
    """一次性核准超出預算：寫入例外並重新驗證，不修改 intents.envelope_json。"""
    log = get_log(verification_id)
    if log is None:
        raise HTTPException(status_code=404, detail="找不到此驗證紀錄")
    req = log["request"]
    intent_id = req.get("intent_id")
    intent = _load_intent(intent_id) if intent_id is not None else None
    if log["source"] == "agent" and intent is None:
        raise HTTPException(status_code=404, detail="找不到對應的 Intent")
    if log["source"] != "agent" or log["block_reason"] != "over_budget":
        raise HTTPException(status_code=409, detail="此筆不可重新授權")

    proposal_code = req["proposal_code"]
    with db.connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO one_time_exceptions"
            " (intent_id, proposal_code, amount, source_verification_id, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                intent_id,
                proposal_code,
                req["amount"],
                verification_id,
                datetime.now().isoformat(timespec="seconds"),
            ),
        )
    # 改選：先前已付款的候選方案（如 A）標示為已改選、未付款，不計入 Executed_Amount
    with db.connect() as conn:
        conn.execute(
            "UPDATE agent_payments SET status = 'switched'"
            " WHERE intent_id = ? AND status = 'executed' AND proposal_code != ?",
            (intent_id, proposal_code),
        )
    remaining = intent["max_amount_total"] - _executed_amount(intent_id)
    tx = VerifyRequest(**req)
    result = rules.decide_agent(intent, tx, remaining, True)
    if result.decision == "allow":
        with db.connect() as conn:
            exists = conn.execute(
                "SELECT 1 FROM agent_payments WHERE intent_id = ? AND proposal_code = ?"
                " AND status = 'executed'",
                (intent_id, proposal_code),
            ).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO agent_payments (intent_id, proposal_code, amount, status)"
                    " VALUES (?, ?, ?, 'executed')",
                    (intent_id, proposal_code, req["amount"]),
                )
    new_id = insert_log(
        scenario=log["scenario"],
        source="agent",
        request=req,
        decision=result.decision,
        risk_level=result.risk_level,
        intent_match=result.intent_match,
        evidence=result.evidence,
        recommended_action=result.recommended_action,
        intent=intent,
        llm_source="none",
        llm_calls=0,
        block_reason=result.block_reason,
        proposal_code=proposal_code,
        parent_verification_id=verification_id,
    )
    return VerificationResponse(
        verification_id=new_id,
        decision=result.decision,
        risk_level=result.risk_level,
        intent_match=IntentMatch(**result.intent_match),
        evidence=result.evidence,
        recommended_action=result.recommended_action,
        llm_source="none",
        next_step="done",
        reauthorizable=False,
        trace=[
            TraceStep(step="envelope", title="意圖封套", status="approved", details=dict(intent)),
            _agent_checks_step(intent, tx, remaining, True),
            _decision_step(result),
        ],
    )


def verify(request: VerifyRequest) -> VerificationResponse:
    """依 source 與是否帶 verification_id 分派。"""
    if request.source == "human":
        if request.verification_id is None:
            return _verify_human_first_layer(request)
        return _verify_human_claim_layer(request)
    if request.agent_type is not None:
        import agent_engine  # 第二幕 Agent 規則引擎（延遲載入避免循環匯入）

        return agent_engine.verify_payment(request)
    return _verify_agent(request)


MANUAL_REVIEW_THRESHOLD = 50_000
DEMO_TRANSFER_MEMO = "示範操作"


def _write_demo_transfer(log: dict) -> bool:
    """把完成的人類轉帳寫入 transfers（transfer_date=DEMO_TODAY，memo 標示示範操作）。
    同一筆驗證紀錄只寫一次。回傳是否新寫入。"""
    req = log["request"]
    memo = f"{DEMO_TRANSFER_MEMO} #{log['id']}"
    with db.connect() as conn:
        if conn.execute("SELECT 1 FROM transfers WHERE memo = ?", (memo,)).fetchone():
            return False
        conn.execute(
            "INSERT INTO transfers (user_id, payee_account, payee_name, amount, transfer_date, memo)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                req["user_id"],
                req["payee_account"],
                req.get("payee_name") or req["payee_account"],
                int(req["amount"]),
                config.DEMO_TODAY[:10],
                memo,
            ),
        )
    return True


def complete_transfer(verification_id: int) -> dict:
    """使用者完成 allow 的轉帳（靜默放行或第三層放行）時，寫入示範轉帳紀錄。"""
    log = get_log(verification_id)
    if log is None:
        raise HTTPException(status_code=404, detail="找不到此驗證紀錄")
    if log["source"] != "human" or log["decision"] != "allow":
        raise HTTPException(status_code=409, detail="只有放行的轉帳可以完成")
    written = _write_demo_transfer(log)
    return {"verification_id": verification_id, "recorded": written}


def _final_decision_step(log: dict, user_action: str, **details: Any) -> TraceStep:
    return TraceStep(
        step="final_decision",
        title="使用者最終決定",
        status=user_action,
        details={
            "user_action": user_action,
            "postponed_until": details.pop("postponed_until", log.get("postponed_until")),
            "audit_log": True,
            **details,
        },
    )


def record_action(
    verification_id: int,
    action: str,
    demo_skip_wait: bool = False,
    confirm_statement: bool | None = None,
    confirm_amount: int | None = None,
) -> dict:
    """postpone / cancel / override：只記錄，不執行轉出，不改變 decision。
    時間以 DEMO_TODAY 為基準。"""
    log = get_log(verification_id)
    if log is None:
        raise HTTPException(status_code=404, detail="找不到此驗證紀錄")
    if log["decision"] == "allow":
        raise HTTPException(status_code=409, detail="此筆驗證已放行，無需延後、取消或覆寫")
    base = datetime.fromisoformat(config.DEMO_TODAY)
    if action == "postpone":
        until = (base + timedelta(minutes=ACTION_DELAY_MINUTES)).isoformat(timespec="seconds")
        update_log(verification_id, user_action="postpone", postponed_until=until)
        return {
            "verification_id": verification_id,
            "action": action,
            "postponed_until": until,
            "trace": [_final_decision_step(log, "postpone", postponed_until=until)],
        }
    if action == "cancel":
        cancelled = base.isoformat(timespec="seconds")
        update_log(verification_id, user_action="cancel", cancelled_at=cancelled)
        return {
            "verification_id": verification_id,
            "action": action,
            "cancelled_at": cancelled,
            "trace": [_final_decision_step(log, "cancel", cancelled_at=cancelled)],
        }

    # override：需已冷靜期延後；demo_skip_wait 可略過時間檢查
    if not log.get("postponed_until"):
        raise HTTPException(status_code=409, detail="請先延後轉帳並完成冷靜期")
    if not demo_skip_wait:
        until = datetime.fromisoformat(log["postponed_until"])
        if datetime.now() < until:
            raise HTTPException(status_code=409, detail="冷靜期尚未結束")
    if confirm_statement is not True:
        raise HTTPException(status_code=422, detail="請先勾選確認聲明")
    amount = log["request"].get("amount")
    if confirm_amount is not None and confirm_amount != amount:
        raise HTTPException(status_code=422, detail="重新輸入的金額與轉帳金額不符")
    override_at = base.isoformat(timespec="seconds")
    manual = amount is not None and amount >= MANUAL_REVIEW_THRESHOLD
    user_action = "manual_review" if manual else "override"
    update_log(
        verification_id,
        user_action=user_action,
        override_at=override_at,
        confirm_statement=1,
    )
    if not manual and log["source"] == "human":
        _write_demo_transfer(log)
    return {
        "verification_id": verification_id,
        "action": action,
        "user_action": user_action,
        "override_at": override_at,
        "confirm_statement": True,
        "executed": not manual,
        "manual_review": manual,
        "trace": [_final_decision_step(log, user_action, override_at=override_at)],
    }


def call_llm_guarded(
    log_id: int, purpose: str, system: str, user: str, fallback_ctx: dict | None
) -> LLMResult:
    """單次驗證最多呼叫 LLM 2 次。llm_calls >= 2 時直接用 Fallback_Store（source=fallback）。
    每次呼叫後累加 llm_calls 並彙整 llm_source。"""
    log = get_log(log_id)
    if log is None:
        raise KeyError(f"找不到驗證紀錄：{log_id}")

    if log["llm_calls"] < MAX_LLM_CALLS:
        result = llm_client.call_llm(purpose, system, user, fallback_ctx)
    else:
        content = fallback_store.get_fallback(purpose, fallback_ctx or {})
        if purpose == "intent_parse":
            result = LLMResult(None, "fallback", content)
        else:
            result = LLMResult(content, "fallback")
        # 超過上限：不再累加呼叫次數，但來源記為 fallback
        update_log(log_id, llm_source=aggregate_llm_source(log["llm_source"], "fallback"))
        return result

    update_log(
        log_id,
        llm_calls=log["llm_calls"] + 1,
        llm_source=aggregate_llm_source(log["llm_source"], result.source),
    )
    return result


def get_record(verification_id: int) -> dict:
    """GET /verification/{id}：完整紀錄；不存在回 404。"""
    log = get_log(verification_id)
    if log is None:
        raise HTTPException(status_code=404, detail="找不到驗證紀錄")
    log["verification_id"] = log["id"]
    return log


def list_logs() -> list[dict]:
    """GET /verifications：依時間由新到舊（同時間以 id 由大到小）。"""
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, created_at, scenario, source, decision, risk_level, user_action "
            "FROM verification_logs ORDER BY created_at DESC, id DESC"
        ).fetchall()
    return [
        {
            "verification_id": r["id"],
            "created_at": r["created_at"],
            "scenario": r["scenario"],
            "source": r["source"],
            "decision": r["decision"],
            "risk_level": r["risk_level"],
            "user_action": r["user_action"],
        }
        for r in rows
    ]
