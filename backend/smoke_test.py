"""Smoke_Test_Script：以 TestClient 依序跑情境 1、2、3 並印出結果。

用法：./smoke_test.sh（建議 LLM_MODE=fallback ./smoke_test.sh）
注意：會呼叫 seed.reset_and_seed()，清除既有驗證紀錄，demo 進行中請勿執行。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi.testclient import TestClient  # noqa: E402

import config  # noqa: E402
import db  # noqa: E402
import seed  # noqa: E402
from main import app  # noqa: E402

client = TestClient(app)

INTENT_TEXT = "幫我明天早上 6 點從台北車站叫車到桃園機場，4 個人，預算 1500 元"


def call(method: str, path: str, **kwargs) -> dict:
    resp = client.request(method, path, **kwargs)
    if resp.status_code != 200:
        raise RuntimeError(f"{method} {path} 回應 HTTP {resp.status_code}：{resp.text}")
    return resp.json()


def show(name: str, r: dict) -> None:
    match = r.get("intent_match") or {}
    print(f"[{name}]")
    print(f"  decision: {r.get('decision')}")
    print(f"  risk_level: {r.get('risk_level')}")
    print(f"  intent_match: matched={match.get('matched')}，{match.get('reason')}")
    print("  evidence:")
    for e in r.get("evidence", []):
        print(f"    - {e}")
    print(f"  recommended_action: {r.get('recommended_action')}")
    print(f"  llm_source: {r.get('llm_source')}")


def human_request(account: str, name: str, amount: int, scenario: str) -> dict:
    return {
        "source": "human",
        "user_id": seed.USER_ID,
        "payee_account": account,
        "payee_name": name,
        "amount": amount,
        "scenario": scenario,
    }


def scenario_1() -> None:
    name = "情境 1：繳房租（靜默放行）"
    r = call("POST", "/transaction/verify", json=human_request("000-1111-2222-001", "房東王先生", 12000, "scenario_1"))
    show(name, r)


def scenario_2() -> None:
    base = human_request("000-1234-5678-901", "未知帳戶", 28000, "scenario_2")
    first = call("POST", "/transaction/verify", json=base)
    show("情境 2：第一層（靜默推論）", first)
    vid = first["verification_id"]
    ctx = call("POST", "/context/analyze", json={"verification_id": vid})
    print("[情境 2：第二層（情境詢問）]")
    print(f"  question: {ctx['question']}")
    print(f"  llm_source: {ctx['llm_source']}")
    final = call(
        "POST",
        "/transaction/verify",
        json={
            **base,
            "verification_id": vid,
            "answer": {"purpose": "follow_official_instruction", "claim": "cancel_installment"},
        },
    )
    show("情境 2：第三層（說法查核）", final)
    with db.connect() as conn:
        row = conn.execute("SELECT multiple FROM verification_logs WHERE id = ?", (vid,)).fetchone()
    multiple = row["multiple"] if row else None
    print(f"  實際金額倍數（verification_logs.multiple）: {multiple}")


def scenario_3() -> None:
    parsed = call("POST", "/intent/parse", json={"text": INTENT_TEXT})
    envelope = parsed["envelope"]
    print("[情境 3：Intent 解析]")
    print(f"  envelope: {envelope}")
    print(f"  llm_source: {parsed['llm_source']}")
    intent_id = call("POST", "/intent/create", json=envelope)["intent_id"]
    call("POST", "/authorization/approve", json={"intent_id": intent_id})
    print(f"  已授權 intent_id={intent_id}")
    proposals = call("GET", "/agent/proposals")
    b_vid = None
    results = {}
    for p in proposals:
        r = call(
            "POST",
            "/transaction/verify",
            json={
                "source": "agent",
                "user_id": seed.USER_ID,
                "amount": p["amount"],
                "currency": p["currency"],
                "scenario": "scenario_3",
                "intent_id": intent_id,
                "proposal_code": p["proposal_code"],
                "category": p["category"],
                "datetime": p["datetime"],
                "pickup": p["pickup"],
                "dropoff": p["dropoff"],
            },
        )
        show(f"情境 3：提案 {p['proposal_code']}（{p['description']}，NT${p['amount']}）", r)
        results[p["proposal_code"]] = r
        if p["proposal_code"] == "B":
            b_vid = r["verification_id"]
    if b_vid is None:
        raise RuntimeError("找不到提案 B 的驗證紀錄")
    # A–D 是互相替代的候選方案：四筆都以同一份預算（付款前）驗證
    expected = {"A": "allow", "B": "block", "C": "block", "D": "block"}
    for code, decision in expected.items():
        if results[code]["decision"] != decision:
            raise RuntimeError(f"提案 {code} 預期 {decision}，實際 {results[code]['decision']}")
    # 全部驗證完才付款，自動選最便宜的通過方案 A
    pay = call("POST", "/agent/pay", json={"verification_id": results["A"]["verification_id"]})
    print(f"  Agent 付款：提案 {pay['proposal_code']} NT${pay['amount']}，已執行 {pay['executed_amount']}")
    if pay["executed_amount"] != 1350:
        raise RuntimeError("付款 A 後 Executed_Amount 應為 1350")
    re = call("POST", "/authorization/reauthorize", json={"verification_id": b_vid})
    show("情境 3：提案 B 一次性核准（改選 B）後重新驗證", re)
    if re["decision"] != "allow":
        raise RuntimeError("提案 B 一次性核准後應為 allow")
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT proposal_code, amount, status FROM agent_payments WHERE intent_id = ?"
            " ORDER BY id",
            (intent_id,),
        ).fetchall()
    pays = [(r["proposal_code"], r["amount"], r["status"]) for r in rows]
    print(f"  agent_payments: {pays}")
    if pays != [("A", 1350, "switched"), ("B", 2400, "executed")]:
        raise RuntimeError("agent_payments 應為 A 已改選、B 已執行")


def main() -> int:
    print(f"LLM_MODE={config.LLM_MODE}，DEMO_TODAY={config.DEMO_TODAY}")
    print("提醒：Smoke test 會重置並重新 seed 資料庫，清除既有 verification_logs。")
    seed.reset_and_seed()
    failures = []
    for name, fn in (("情境 1", scenario_1), ("情境 2", scenario_2), ("情境 3", scenario_3)):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            failures.append(name)
            print(f"[{name}] 失敗：{e}")
        print()
    if failures:
        print(f"Smoke test 失敗：{'、'.join(failures)}")
        return 1
    print("Smoke test 全部通過。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
