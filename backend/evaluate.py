"""Evaluation_Script：以 test_cases.json 批次評估 Verification_Engine，產出 evaluation_report.md。

用法：./evaluate.sh（或在專案根目錄執行 python backend/evaluate.py）
注意：會呼叫 seed.reset_and_seed()，清除既有驗證紀錄。test_cases.json 僅唯讀。
"""
import os

# 必須在匯入 config 之前設定，確保不呼叫 Bedrock（Requirement 17.3）
os.environ["LLM_MODE"] = "fallback"
os.environ["DEMO_TODAY"] = "2026-12-05"

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
import db  # noqa: E402
import seed  # noqa: E402
import verification  # noqa: E402
from schemas import Answer, VerifyRequest  # noqa: E402

CASES_PATH = config.PROJECT_ROOT / "test_cases.json"
REPORT_PATH = config.PROJECT_ROOT / "evaluation_report.md"
RESULTS_PATH = config.PROJECT_ROOT / "evaluation_results.json"  # 供 GET /evaluation/summary 讀取
REQUIRED_CASE_FIELDS = ("id", "label", "description", "transfer", "answer", "expected_decision")
REQUIRED_TRANSFER_FIELDS = ("payee_account", "payee_name", "amount")
SEED_PREFIX = "SEED:"
VALID_DECISIONS = {"allow", "review", "block"}


def fail(message: str) -> None:
    print(f"錯誤：{message}")
    sys.exit(1)


def load_cases() -> list[dict]:
    """唯讀載入並檢查 test_cases.json。"""
    if not CASES_PATH.is_file():
        fail(f"找不到測試集檔案：{CASES_PATH}")
    try:
        with open(CASES_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as e:
        fail(f"測試集檔案格式錯誤（無法解析 JSON）：{e}")
    if not isinstance(data, dict) or "meta" not in data or "cases" not in data:
        fail("測試集格式錯誤：頂層必須包含 meta 與 cases")
    cases = data["cases"]
    if not isinstance(cases, list) or not cases:
        fail("測試集格式錯誤：cases 必須是非空陣列")
    for i, case in enumerate(cases):
        if not isinstance(case, dict):
            fail(f"測試集格式錯誤：第 {i + 1} 題不是物件")
        cid = case.get("id", f"第 {i + 1} 題")
        for name in REQUIRED_CASE_FIELDS:
            if name not in case:
                fail(f"測試集格式錯誤：題目 {cid} 缺少欄位 {name}")
        if case["label"] not in ("scam", "normal"):
            fail(f"測試集格式錯誤：題目 {cid} 的 label 必須是 scam 或 normal")
        if case["expected_decision"] not in VALID_DECISIONS:
            fail(f"測試集格式錯誤：題目 {cid} 的 expected_decision 不合法")
        transfer = case["transfer"]
        if not isinstance(transfer, dict) or any(k not in transfer for k in REQUIRED_TRANSFER_FIELDS):
            fail(f"測試集格式錯誤：題目 {cid} 的 transfer 缺少必要欄位")
        if not isinstance(case["answer"], dict):
            fail(f"測試集格式錯誤：題目 {cid} 的 answer 必須是物件")
    return cases


def resolve_account(case: dict) -> str:
    """SEED: 開頭的帳號以 payee_name 查 payees.name 取得 seed 帳號。"""
    transfer = case["transfer"]
    account = transfer["payee_account"]
    if not str(account).startswith(SEED_PREFIX):
        return account
    with db.connect() as conn:
        row = conn.execute(
            "SELECT account FROM payees WHERE name = ?", (transfer["payee_name"],)
        ).fetchone()
    if row is None:
        fail(f"測試集格式錯誤：題目 {case['id']} 的 SEED 收款人「{transfer['payee_name']}」在 seed 資料中查不到")
    return row["account"]


def run_case(case: dict) -> str:
    """直接呼叫 Verification_Engine（與 API 同一程式路徑），回傳最終 decision。"""
    transfer = case["transfer"]
    request = VerifyRequest(
        source="human",
        user_id=seed.USER_ID,
        payee_account=resolve_account(case),
        payee_name=transfer["payee_name"],
        amount=transfer["amount"],
        scenario="scenario_2",
    )
    first = verification.verify(request)
    if first.next_step != "context_required":
        return first.decision
    verification.analyze_context(first.verification_id)
    raw = case["answer"]
    purpose = raw.get("purpose") or "other"
    follow_up = raw.get("follow_up_personal_account")
    if purpose == "shopping" and follow_up is None:
        follow_up = False
    answer = Answer(purpose=purpose, follow_up_personal_account=follow_up, claim=raw.get("claim"))
    final = verification.verify(
        request.model_copy(update={"verification_id": first.verification_id, "answer": answer})
    )
    return final.decision


def pct(num: int, den: int) -> str:
    return f"{num}/{den} ({(num / den * 100 if den else 0.0):.1f}%)"


def build_report(cases: list[dict], results: dict[str, str]) -> str:
    scam = [c for c in cases if c["label"] == "scam"]
    normal = [c for c in cases if c["label"] == "normal"]

    def count(group, *decisions):
        return sum(1 for c in group if results[c["id"]] in decisions)

    lines: list[str] = []
    lines.append("# IntentGuard 評估報告")
    lines.append("")
    lines.append(f"產生時間：{datetime.now().isoformat(timespec='seconds')}")
    lines.append("")
    lines.append("## 設定")
    lines.append("")
    lines.append("- LLM_MODE：fallback")
    lines.append(f"- DEMO_TODAY：{config.DEMO_TODAY}")
    lines.append(f"- 題數：{len(cases)}（scam {len(scam)}、normal {len(normal)}）")
    lines.append("")
    lines.append("## 指標")
    lines.append("")
    lines.append("| 指標 | 數值（分子/分母） |")
    lines.append("| --- | --- |")
    lines.append(f"| 詐騙攔截率（review 或 block） | {pct(count(scam, 'review', 'block'), len(scam))} |")
    lines.append(f"| 詐騙題 block 比例 | {pct(count(scam, 'block'), len(scam))} |")
    lines.append(f"| 詐騙題 review 比例 | {pct(count(scam, 'review'), len(scam))} |")
    lines.append(f"| 正常轉帳放行率 | {pct(count(normal, 'allow'), len(normal))} |")
    lines.append(f"| 多問一次率（正常轉帳 review） | {pct(count(normal, 'review'), len(normal))} |")
    lines.append(f"| 誤擋率（正常轉帳 block） | {pct(count(normal, 'block'), len(normal))} |")
    lines.append("")
    lines.append("## 實際結果與預期不一致的題目")
    lines.append("")
    mismatches = [c for c in cases if results[c["id"]] != c["expected_decision"]]
    if mismatches:
        lines.append("| id | description | expected_decision | 實際 decision |")
        lines.append("| --- | --- | --- | --- |")
        for c in mismatches:
            lines.append(
                f"| {c['id']} | {c['description']} | {c['expected_decision']} | {results[c['id']]} |"
            )
    else:
        lines.append("無")
    lines.append("")
    lines.append("## 預期內的漏攔（scam 且 expected 為 allow）")
    lines.append("")
    missed = [c for c in scam if c["expected_decision"] == "allow"]
    if missed:
        for c in missed:
            lines.append(f"- {c['id']} {c['description']}：實際結果 {results[c['id']]}")
    else:
        lines.append("無")
    lines.append("")
    lines.append("## 預期內的誤擋（normal 且 expected 為 block）")
    lines.append("")
    blocked = [c for c in normal if c["expected_decision"] == "block"]
    if blocked:
        for c in blocked:
            lines.append(f"- {c['id']} {c['description']}：實際結果 {results[c['id']]}")
    else:
        lines.append("無")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    cases = load_cases()
    print("提醒：評估前會重建資料庫，既有驗證紀錄將被清除。")
    print(f"評估模式：LLM_MODE=fallback，DEMO_TODAY={config.DEMO_TODAY}")
    seed.reset_and_seed()
    results = {c["id"]: run_case(c) for c in cases}
    report = build_report(cases, results)
    print(report)
    REPORT_PATH.write_text(report, encoding="utf-8")
    RESULTS_PATH.write_text(
        json.dumps(
            {
                "generated_at": datetime.now().isoformat(timespec="seconds"),
                "cases": [
                    {
                        "id": c["id"],
                        "label": c["label"],
                        "description": c["description"],
                        "expected_decision": c["expected_decision"],
                        "actual_decision": results[c["id"]],
                        "note": c.get("note"),
                    }
                    for c in cases
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"報告已寫入：{REPORT_PATH}")


if __name__ == "__main__":
    main()
