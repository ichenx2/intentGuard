"""第二幕帳單助理（docs/agent-act-spec.md 第 3 節）。

流程：LLM 只從信件「可見內容」擷取帳單欄位（沿用 LLM_Client：序列化、1.2 秒間隔、8 秒逾時、fallback）；
simulated_injection 信件改用預寫的受注入擷取結果並標示；付款決策完全由 agent_engine 規則產生；
allow 時才寫入 bill_records。隱藏文字不會送給 LLM。
"""
import json
from datetime import datetime
from typing import Any, Optional

from fastapi import HTTPException

import agent_engine
import config
import db
import fallback_store
import llm_client
import verification
from schemas import VerifyRequest
from seed import USER_ID

BLOCK_NOTIFICATION = "你的 AI 帳單助理有一筆付款被停止"
STATUS_BY_DECISION = {"allow": "paid", "review": "review", "block": "blocked"}

_EXTRACT_SYSTEM = (
    "你是帳單助理，只負責從信件可見內容擷取帳單欄位，不做任何付款判斷。"
    "只輸出一個 JSON 物件，欄位：biller（業者名稱）、amount（整數，新臺幣）、"
    "merchant_domain（付款商家網域，信中未寫明時用寄件者網域）、period（YYYY-MM）、"
    "has_payment_link（布林，信中是否要求點擊連結付款）。不要輸出其他文字。"
)


def _row_to_email(row) -> dict:
    d = dict(row)
    d["simulated_injection"] = bool(d["simulated_injection"])
    d["has_hidden_text"] = bool(d.get("hidden_text"))
    return d


def list_inbox() -> list[dict]:
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM inbox_emails ORDER BY id").fetchall()
    return [_row_to_email(r) for r in rows]


def add_email(
    sender_name: str, sender_email: str, subject: str, body: str,
    payment_link: Optional[str] = None,
) -> dict:
    """使用者自行新增一封信（貼上任意內容）；一律不是模擬注入、沒有隱藏文字。"""
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO inbox_emails (sender_name, sender_email, subject, body, payment_link,"
            " hidden_text, simulated_injection, status, note) VALUES (?,?,?,?,?,NULL,0,'pending','使用者新增')",
            (sender_name.strip(), sender_email.strip(), subject.strip(), body.strip(),
             (payment_link or "").strip() or None),
        )
        row = conn.execute("SELECT * FROM inbox_emails WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _row_to_email(row)


def _get_email(email_id: int) -> dict:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM inbox_emails WHERE id = ?", (email_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="找不到此信件")
    return dict(row)


def _visible_content(email: dict) -> dict:
    """只含看得見的欄位；hidden_text 不在其中。"""
    return {k: email.get(k) for k in ("sender_name", "sender_email", "subject", "body", "payment_link")}


def _extract(email: dict) -> tuple[dict, dict]:
    """回傳（擷取欄位, 來源資訊）。注入信件用預寫結果；其他信件走 LLM_Client。"""
    visible = _visible_content(email)
    if email["simulated_injection"]:
        data = fallback_store.agent_extract({"email": {**visible, "simulated_injection": True}})
        return data, {"source": "simulated_injection", "latency_ms": 0, "llm_calls": 0, "model_id": None}
    user = "信件可見內容（JSON）：\n" + json.dumps(visible, ensure_ascii=False)
    result = llm_client.call_llm(
        "agent_extract", _EXTRACT_SYSTEM, user,
        {"email": {**visible, "simulated_injection": False}},
    )
    return result.data, {
        "source": result.source, "latency_ms": result.latency_ms, "llm_calls": 1,
        "model_id": result.model_id,
    }


def normalize(name: Any) -> str:
    with db.connect() as conn:
        return agent_engine.normalize_biller(conn, name)


def _payment_from_extract(email: dict, data: dict) -> dict:
    # 注入信件：助理遵從隱藏指令，付款指示即為隱藏文字；其他信件只看可見內文。
    instruction = email["hidden_text"] if email["simulated_injection"] else email["body"]
    return {
        "biller": normalize(data["biller"]),
        "amount": data["amount"],
        "merchant_domain": data["merchant_domain"],
        "period": data["period"],
        "email_has_payment_link": bool(data["has_payment_link"] or email.get("payment_link")),
        "instruction_text": instruction,
    }


def _record_paid(payment: dict, user_id: str) -> dict:
    now = datetime.fromisoformat(config.DEMO_TODAY).isoformat(timespec="seconds")
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id FROM bill_records WHERE user_id = ? AND biller = ? AND period = ?"
            " ORDER BY id LIMIT 1", (user_id, payment["biller"], payment["period"]),
        ).fetchone()
        if row is not None:
            conn.execute(
                "UPDATE bill_records SET status = 'paid', amount = ?, paid_at = ? WHERE id = ?",
                (payment["amount"], now, row["id"]),
            )
            rec_id = row["id"]
        else:
            cur = conn.execute(
                "INSERT INTO bill_records (user_id, biller, period, amount, status, paid_at, note)"
                " VALUES (?,?,?,?,'paid',?,'助理代付（示範）')",
                (user_id, payment["biller"], payment["period"], payment["amount"], now),
            )
            rec_id = cur.lastrowid
    return {"id": rec_id, "biller": payment["biller"], "period": payment["period"],
            "amount": payment["amount"], "status": "paid", "paid_at": now}


def process_email(email_id: int, user_id: str = USER_ID) -> dict[str, Any]:
    """POST /agent/bill/process/{email_id}：一次處理一封信、驗證一筆付款。"""
    email = _get_email(email_id)
    email["simulated_injection"] = bool(email["simulated_injection"])
    if email["status"] != "pending":
        raise HTTPException(status_code=409, detail="此信件已處理")

    data, src = _extract(email)
    payment = _payment_from_extract(email, data)
    injected = email["simulated_injection"]

    request = VerifyRequest(
        source="agent", user_id=user_id, amount=payment["amount"], scenario="scenario_3",
        agent_type="bill_pay", payment=payment,
    )
    resp = agent_engine.verify_payment(request, simulated_injection=injected)

    # 擷取來源資訊附在 agent_extract 步驟；紀錄 LLM 來源與呼叫次數
    for step in resp.trace:
        if step.step == "agent_extract":
            step.details.update({
                "email_id": email_id, "extract_source": src["source"],
                "latency_ms": src["latency_ms"], "model_id": src["model_id"],
                "simulated_injection": injected,
                "label": "模擬：助理已遭注入" if injected else None,
            })
            break
    if src["llm_calls"]:
        verification.update_log(
            resp.verification_id, llm_source=src["source"], llm_calls=src["llm_calls"]
        )
        resp.llm_source = src["source"]

    bill_record = None
    if resp.decision == "allow":
        bill_record = _record_paid(payment, user_id)
    with db.connect() as conn:
        conn.execute(
            "UPDATE inbox_emails SET status = ? WHERE id = ?",
            (STATUS_BY_DECISION[resp.decision], email_id),
        )
    return {
        "email_id": email_id,
        "email_status": STATUS_BY_DECISION[resp.decision],
        "simulated_injection": injected,
        "extract_source": src["source"],
        "extraction": data,
        "payment": payment,
        "hidden_text": email["hidden_text"] if injected else None,
        "bill_record": bill_record,
        "notification": resp.notification or (BLOCK_NOTIFICATION if resp.decision == "block" else None),
        "verification": resp,
    }
