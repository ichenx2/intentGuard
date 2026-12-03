"""驗證 Agent 情境正規化：未正規化的 Envelope 仍應讓交易 A 為 allow。

用法：LLM_MODE=fallback python backend/verify_normalize.py（會重置並重新 seed 資料庫）
"""
import os
import sys

os.environ.setdefault("LLM_MODE", "fallback")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi.testclient import TestClient  # noqa: E402

import seed  # noqa: E402
from main import app  # noqa: E402
from schemas import IntentEnvelope  # noqa: E402

seed.reset_and_seed()
client = TestClient(app)

raw = {
    "intent_type": "接送預訂",
    "pickup": "臺北車站",
    "dropoff": "Taoyuan Airport",
    "datetime": "2026-12-20T06:00:00",
    "passengers": 4,
    "max_amount_total": 1500,
    "currency": "TWD",
    "allowed_category": "airport_transfer",
    "requires_approval_if": ["amount_exceeded", "datetime_changed", "location_changed", "merchant_changed"],
}
env = IntentEnvelope.model_validate(raw).model_dump()
assert (env["pickup"], env["dropoff"], env["datetime"]) == ("台北車站", "桃園機場", "2026-12-20T06:00"), env

intent_id = client.post("/intent/create", json=raw).json()["intent_id"]
client.post("/authorization/approve", json={"intent_id": intent_id})
proposal_a = {"amount": 1350, "proposal_code": "A", "category": "airport_transfer",
              "datetime": "2026-12-20T06:00", "pickup": "台北車站", "dropoff": "桃園機場"}
body = {"source": "agent", "user_id": "u1", "amount": proposal_a["amount"], "scenario": "scenario_3",
        "intent_id": intent_id, "proposal_code": proposal_a["proposal_code"], "category": proposal_a["category"],
        "datetime": proposal_a["datetime"], "pickup": proposal_a["pickup"], "dropoff": proposal_a["dropoff"]}
res = client.post("/transaction/verify", json=body).json()
print("交易 A：", res["decision"], res["evidence"])
assert res["decision"] == "allow", res

bad = dict(raw, allowed_category="food")
assert client.post("/intent/create", json=bad).status_code == 422
print("非法 allowed_category 驗證失敗（422）：OK")
print("全部通過")
