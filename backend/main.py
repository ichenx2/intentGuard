"""FastAPI app：CORS 與路由。"""
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

import agent_simulator
import claim_layer
import config
import db
import evaluate_summary
import seed
import verification
from schemas import (
    ActionRequest,
    AuthorizationApproveRequest,
    ClaimItem,
    ContextAnalyzeRequest,
    ContextResponse,
    IntentCreateResponse,
    IntentEnvelope,
    IntentParseRequest,
    ReauthorizeRequest,
    VerificationResponse,
    VerifyRequest,
)

app = FastAPI(title="IntentGuard")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

db.ensure_db()


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "llm_mode": config.LLM_MODE,
        "model_id": config.BEDROCK_MODEL_ID or None,
    }


@app.post("/transaction/verify", response_model=VerificationResponse)
def transaction_verify(request: VerifyRequest) -> VerificationResponse:
    return verification.verify(request)


@app.post("/context/analyze", response_model=ContextResponse)
def context_analyze(request: ContextAnalyzeRequest) -> dict:
    return verification.analyze_context(request.verification_id)


@app.get("/claims", response_model=list[ClaimItem])
def get_claims(purpose: Optional[str] = None) -> list[dict]:
    with db.connect() as conn:
        return claim_layer.list_claims(conn, purpose)


@app.post("/verification/{verification_id}/action")
def verification_action(verification_id: int, request: ActionRequest) -> dict:
    return verification.record_action(
        verification_id,
        request.action,
        demo_skip_wait=request.demo_skip_wait,
        confirm_statement=request.confirm_statement,
        confirm_amount=request.confirm_amount,
    )


@app.post("/intent/parse")
def intent_parse(request: IntentParseRequest) -> dict:
    return verification.parse_intent(request.text)


@app.post("/intent/create", response_model=IntentCreateResponse)
def intent_create(envelope: IntentEnvelope) -> dict:
    return {"intent_id": verification.create_intent(envelope.model_dump())}


@app.post("/authorization/approve")
def authorization_approve(request: AuthorizationApproveRequest) -> dict:
    return verification.approve_intent(request.intent_id)


@app.get("/agent/proposals")
def agent_proposals(intent_id: Optional[int] = None) -> list[dict]:
    if intent_id is None:
        return agent_simulator.get_proposals()
    intent = verification._load_intent(intent_id)
    if intent is None:
        raise HTTPException(status_code=404, detail="找不到此 Intent")
    return agent_simulator.get_proposals(intent)


@app.post("/agent/pay")
def agent_pay(request: ReauthorizeRequest) -> dict:
    return verification.pay_proposal(request.verification_id)


@app.post("/authorization/reauthorize", response_model=VerificationResponse)
def authorization_reauthorize(request: ReauthorizeRequest) -> VerificationResponse:
    return verification.reauthorize(request.verification_id)


@app.get("/verifications")
def get_verifications() -> list[dict]:
    return verification.list_logs()


@app.get("/verification/{verification_id}")
def get_verification(verification_id: int) -> dict:
    return verification.get_record(verification_id)


EVALUATION_REPORT_PATH = Path(__file__).resolve().parent.parent / "evaluation_report.md"


@app.get("/evaluation/report")
def evaluation_report() -> dict:
    if not EVALUATION_REPORT_PATH.is_file():
        raise HTTPException(status_code=404, detail="尚無評估報告，請先執行 evaluate.sh")
    content = EVALUATION_REPORT_PATH.read_text(encoding="utf-8")
    mtime = datetime.fromtimestamp(EVALUATION_REPORT_PATH.stat().st_mtime)
    return {"content": content, "generated_at": mtime.isoformat(timespec="seconds")}


@app.get("/hotlines")
def get_hotlines() -> list[dict]:
    with db.connect() as conn:
        rows = conn.execute("SELECT name, phone, note FROM hotlines ORDER BY id").fetchall()
    return [dict(r) for r in rows]


@app.get("/evaluation/summary")
def evaluation_summary() -> dict:
    try:
        return evaluate_summary.build_summary()
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail="尚無評估報告，請先執行 evaluate.sh")


@app.post("/demo/reset")
def demo_reset() -> dict:
    seed.reset_and_seed()
    return {"status": "ok"}
