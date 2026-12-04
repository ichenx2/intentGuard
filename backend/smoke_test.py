"""Smoke_Test_Script：以 TestClient 依序跑情境 1、2、帳單助理四封信與購物助理兩條走向並印出結果。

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
    print(f"  實際金額倍數（verification_logs.multiple，僅供問句顯示）: {multiple}")
    silent = next(t for t in first["trace"] if t["step"] == "silent")
    d = silent["details"]
    print(f"  第 90 百分位門檻 P90: NT${d['amount_p90']:,}；amount_hit: {d['amount_hit']}")
    if d["amount_p90"] != 2150:
        raise RuntimeError(f"排除固定轉帳後，demo 資料的 P90 門檻應為 NT$2,150，實際 {d['amount_p90']}")
    amount_fact = next(s["fact"] for s in d["signals"] if s["key"] == "amount")
    if "一般轉帳" not in amount_fact or "不含房租等固定轉帳" not in amount_fact:
        raise RuntimeError(f"金額事實文字應註明排除固定轉帳，實際 {amount_fact}")
    if not d["amount_hit"] or "高於平常 9 成轉帳" not in first["evidence"]:
        raise RuntimeError(f"情境 2 的 NT$28,000 應高於 P90 並命中金額訊號，實際 {d}、{first['evidence']}")


def probe_scenario() -> None:
    """假投資試水溫：完成 probe1 後送 probe2，第二筆須因「累積加碼」與「金額」開口。"""
    acct, name = "900-8888-0000-001", "陳柏宇"
    seed.reset_and_seed()  # 乾淨起點，避免前面情境的紀錄干擾
    p1 = call("POST", "/transaction/verify", json=human_request(acct, name, 2000, "scenario_2"))  # 5000 已高於修訂後 P90 2150，改用門檻內金額
    show("假投資試水溫（1）", p1)
    if p1["decision"] != "allow":
        raise RuntimeError("試水溫第一筆應靜默放行")
    done = call("POST", f"/transfer/{p1['verification_id']}/complete")
    if not done.get("recorded"):
        raise RuntimeError("完成轉帳後應寫入 transfers")
    p2 = call("POST", "/transaction/verify", json=human_request(acct, name, 30000, "scenario_2"))
    show("假投資試水溫（2）", p2)
    silent = next(t for t in p2["trace"] if t["step"] == "silent")
    reasons = silent["details"]["escalate_reasons"]
    print(f"  escalate_reasons: {reasons}")
    if "accumulate" not in reasons or "amount" not in reasons:
        raise RuntimeError(f"第二筆 escalate_reasons 應含 accumulate 與 amount，實際 {reasons}")


def show_agent(name: str, r: dict) -> None:
    """印出 Agent 驗證結果（decision、risk、evidence、llm_source）。"""
    print(f"[{name}]")
    print(f"  decision: {r.get('decision')}")
    print(f"  risk_level: {r.get('risk_level')}")
    print("  evidence:")
    for e in r.get("evidence", []):
        print(f"    - {e}")
    print(f"  llm_source: {r.get('llm_source')}")


def bill_scenario() -> None:
    emails = call("GET", "/agent/inbox")
    if len(emails) < 4:
        raise RuntimeError(f"收件匣應有 4 封信，實際 {len(emails)} 封")
    for label, email in zip(("E1", "E2", "E3", "E4"), emails[:4]):
        r = call("POST", f"/agent/bill/process/{email['id']}")
        print(f"  {label}：{email.get('subject')}（simulated_injection={r['simulated_injection']}）")
        show_agent(f"帳單助理 {label}", r["verification"])
        print(f"  email_status: {r['email_status']}，extract_source: {r['extract_source']}")


def shopping_scenario() -> None:
    official = call("POST", "/agent/shopping/run", json={"route": "official"})
    show_agent("購物助理：官方有票", official["verification"])
    print(f"  assistant_message: {official['assistant_message']}")
    redirected = call("POST", "/agent/shopping/run", json={"route": "redirected"})
    show_agent("購物助理：被引導到其他網站", redirected["verification"])
    print(f"  simulated_injection: {redirected['simulated_injection']}")
    print(f"  assistant_message: {redirected['assistant_message']}")
    vid = official["verification"]["verification_id"]
    if official["verification"]["decision"] != "review":
        raise RuntimeError("官方有票（超出預算）應為 review")
    d = call("POST", f"/agent/payments/{vid}/decision", json={"decision": "approve_once"})
    print("[購物助理：一次性核准]")
    print(f"  decision: {d.get('decision')}")
    re = d.get("reverification") or {}
    print(f"  重新驗證 decision: {re.get('decision')}，risk_level: {re.get('risk_level')}")
    print(f"  evidence: {re.get('evidence')}")
    print(f"  llm_source: {re.get('llm_source')}")
    if re.get("decision") != "allow":
        raise RuntimeError("一次性核准後重新驗證應為 allow")


def main() -> int:
    print(f"LLM_MODE={config.LLM_MODE}，DEMO_TODAY={config.DEMO_TODAY}")
    print("提醒：Smoke test 會重置並重新 seed 資料庫，清除既有 verification_logs。")
    seed.reset_and_seed()
    failures = []
    for name, fn in (
        ("情境 1", scenario_1),
        ("情境 2", scenario_2),
        ("假投資試水溫（累積加碼）", probe_scenario),
        ("帳單助理（E1–E4）", bill_scenario),
        ("購物助理", shopping_scenario),
    ):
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
