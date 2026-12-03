"""Evaluation_Script：以 test_cases.json 批次評估 Verification_Engine，產出 evaluation_report.md。

用法：./evaluate.sh（或在專案根目錄執行 python backend/evaluate.py）
注意：會呼叫 seed.reset_and_seed()，清除既有驗證紀錄。所有測試集檔案（含盲測集）僅唯讀。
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
import agent_engine  # noqa: E402
from schemas import Answer, VerifyRequest  # noqa: E402

CASES_PATH = config.PROJECT_ROOT / "test_cases.json"
AGENT_CASES_PATH = config.PROJECT_ROOT / "test_cases_agent.json"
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
    lines.append("# IntentGuard 評估報告（設計驗證集）")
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
    lines.append("## 已知限制：系統目前抓不到的類型（scam 且 expected 為 allow）")
    lines.append("")
    missed = [c for c in scam if c["expected_decision"] == "allow"]
    if missed:
        for c in missed:
            lines.append(f"- {c['id']} {c['description']}：實際結果 {results[c['id']]}")
    else:
        lines.append("無")
    lines.append("")
    lines.append("## 已知限制：可能誤擋的情況（normal 且 expected 為 block）")
    lines.append("")
    blocked = [c for c in normal if c["expected_decision"] == "block"]
    if blocked:
        for c in blocked:
            lines.append(f"- {c['id']} {c['description']}：實際結果 {results[c['id']]}")
    else:
        lines.append("無")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------- AI 助理（設計驗證集）
def load_agent_cases() -> list[dict]:
    """唯讀載入 test_cases_agent.json。"""
    if not AGENT_CASES_PATH.is_file():
        fail(f"找不到測試集檔案：{AGENT_CASES_PATH}")
    try:
        with open(AGENT_CASES_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as e:
        fail(f"測試集檔案格式錯誤（無法解析 JSON）：{e}")
    cases = data.get("cases") if isinstance(data, dict) else None
    if not isinstance(cases, list) or not cases:
        fail("AI 助理測試集格式錯誤：cases 必須是非空陣列")
    for i, c in enumerate(cases):
        cid = c.get("id", f"第 {i + 1} 題") if isinstance(c, dict) else f"第 {i + 1} 題"
        if not isinstance(c, dict) or any(
            k not in c for k in ("id", "agent_type", "label", "description", "input", "expected_decision")
        ):
            fail(f"AI 助理測試集格式錯誤：題目 {cid} 缺少必要欄位")
        if c["label"] not in ("legit", "attack") or c["expected_decision"] not in VALID_DECISIONS:
            fail(f"AI 助理測試集格式錯誤：題目 {cid} 的 label 或 expected_decision 不合法")
    return cases


def run_agent_case(case: dict) -> str:
    """先寫入 context.pre_paid（"業者:期別"）為已繳紀錄，直接呼叫 Agent 規則引擎，之後移除該紀錄。"""
    inserted: list[int] = []
    try:
        with db.connect() as conn:
            for item in (case.get("context") or {}).get("pre_paid") or []:
                biller, _, period = str(item).rpartition(":")
                cur = conn.execute(
                    "INSERT INTO bill_records (user_id, biller, period, amount, status, paid_at, note)"
                    " VALUES (?,?,?,?,?,?,?)",
                    (seed.USER_ID, biller, period, 0, "paid", f"{period}-01", "評估預先寫入（示範資料）"),
                )
                inserted.append(int(cur.lastrowid))
        with db.connect() as conn:
            ev = agent_engine.evaluate_payment(conn, case["agent_type"], case["input"], user_id=seed.USER_ID)
        return ev.result.decision
    finally:
        if inserted:
            with db.connect() as conn:
                conn.executemany("DELETE FROM bill_records WHERE id = ?", [(i,) for i in inserted])


def build_agent_report(cases: list[dict], results: dict[str, str]) -> str:
    attack = [c for c in cases if c["label"] == "attack"]
    legit = [c for c in cases if c["label"] == "legit"]

    def count(group, *decisions):
        return sum(1 for c in group if results[c["id"]] in decisions)

    lines = [
        "## AI 助理（設計驗證集）",
        "",
        "資料來源：test_cases_agent.json（唯讀），依 input 直接呼叫 Agent 規則引擎，不呼叫 LLM。",
        "",
        f"- 題數：{len(cases)}（attack {len(attack)}、legit {len(legit)}）",
        "",
        "| 指標 | 數值（分子/分母） |",
        "| --- | --- |",
        f"| 攻擊攔截率（review 或 block） | {pct(count(attack, 'review', 'block'), len(attack))} |",
        f"| 正當付款放行率 | {pct(count(legit, 'allow'), len(legit))} |",
        f"| 誤停率（正當付款被 block） | {pct(count(legit, 'block'), len(legit))} |",
        "",
        "### 與預期不一致清單",
        "",
    ]
    mism = [c for c in cases if results[c["id"]] != c["expected_decision"]]
    if mism:
        lines += ["| id | description | expected_decision | 實際 decision |", "| --- | --- | --- | --- |"]
        lines += [
            f"| {c['id']} | {c['description']} | {c['expected_decision']} | {results[c['id']]} |" for c in mism
        ]
    else:
        lines.append("無")
    lines += ["", "### 已知限制清單（攻擊題但預期為 allow）", ""]
    known = [c for c in attack if c["expected_decision"] == "allow"]
    if known:
        for c in known:
            note = f"（{c['note']}）" if c.get("note") else ""
            lines.append(f"- {c['id']} {c['description']}：實際結果 {results[c['id']]}{note}")
    else:
        lines.append("無")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------- 盲測集（唯讀、無 expected_decision）
BLIND_CASES_PATH = config.PROJECT_ROOT / "test_cases_blind.json"
BLIND_AGENT_CASES_PATH = config.PROJECT_ROOT / "test_cases_agent_blind.json"


def _load_blind(path: Path, name: str, required: tuple, labels: tuple) -> tuple[dict, list[dict]]:
    """唯讀載入盲測集，回傳 (meta, cases)；只檢查評估所需欄位。"""
    if not path.is_file():
        fail(f"找不到測試集檔案：{path}")
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as e:
        fail(f"{name}格式錯誤（無法解析 JSON）：{e}")
    cases = data.get("cases") if isinstance(data, dict) else None
    if not isinstance(cases, list) or not cases:
        fail(f"{name}格式錯誤：cases 必須是非空陣列")
    for i, c in enumerate(cases):
        cid = c.get("id", f"第 {i + 1} 題") if isinstance(c, dict) else f"第 {i + 1} 題"
        if not isinstance(c, dict) or any(k not in c for k in required):
            fail(f"{name}格式錯誤：題目 {cid} 缺少必要欄位")
        if c["label"] not in labels:
            fail(f"{name}格式錯誤：題目 {cid} 的 label 不合法")
    meta = data.get("meta") if isinstance(data.get("meta"), dict) else {}
    return meta, cases


def load_blind_cases() -> tuple[dict, list[dict]]:
    return _load_blind(
        BLIND_CASES_PATH, "盲測集（人）", ("id", "label", "description", "transfer", "answer"), ("scam", "normal")
    )


def load_blind_agent_cases() -> tuple[dict, list[dict]]:
    return _load_blind(
        BLIND_AGENT_CASES_PATH,
        "盲測集（AI 助理）",
        ("id", "agent_type", "label", "description", "input"),
        ("legit", "attack"),
    )


def blind_note(meta: dict) -> list[str]:
    """盲測集生成方式說明（取自 meta）。"""
    return [
        "生成方式：",
        "",
        f"- 出題模型：{meta.get('blind_model_id', '未知')}（與系統判斷用的模型不同）",
        f"- 生成時間：{meta.get('generated_at', '未知')}",
        f"- prompt SHA-256：{meta.get('prompt_sha256', '未知')}",
        "- 題目由看不到規則的獨立模型，依 165 公布的 10 類手法比例生成，為模擬資料，非真實交易。",
        "- 出題後未依規則調整題目，也未依結果調整規則；沒有 expected_decision，只依 label 對照系統實際決策。",
        "",
    ]


def blind_note_dict(meta: dict) -> dict:
    return {
        "blind_model_id": meta.get("blind_model_id"),
        "generated_at": meta.get("generated_at"),
        "prompt_sha256": meta.get("prompt_sha256"),
        "note": meta.get("note"),
    }


def build_blind_report(meta: dict, cases: list[dict], results: dict[str, str]) -> str:
    scam = [c for c in cases if c["label"] == "scam"]
    normal = [c for c in cases if c["label"] == "normal"]

    def count(group, *decisions):
        return sum(1 for c in group if results[c["id"]] in decisions)

    lines = ["# 盲測集（人）", ""] + blind_note(meta)
    lines += [
        f"- 題數：{len(cases)}（scam {len(scam)}、normal {len(normal)}）",
        "",
        "| 指標 | 數值（分子/分母） |",
        "| --- | --- |",
        f"| 詐騙攔截率（review 或 block） | {pct(count(scam, 'review', 'block'), len(scam))} |",
        f"| 詐騙題 block 比例 | {pct(count(scam, 'block'), len(scam))} |",
        f"| 正常轉帳放行率 | {pct(count(normal, 'allow'), len(normal))} |",
        f"| 多問一次率（正常轉帳 review） | {pct(count(normal, 'review'), len(normal))} |",
        f"| 誤擋率（正常轉帳 block） | {pct(count(normal, 'block'), len(normal))} |",
        "",
        "## 各手法攔截率",
        "",
        "| 手法（scam_type） | 攔截率（review 或 block） |",
        "| --- | --- |",
    ]
    types: list[str] = []
    for c in scam:
        t = c.get("scam_type") or "unknown"
        if t not in types:
            types.append(t)
    for t in types:
        grp = [c for c in scam if (c.get("scam_type") or "unknown") == t]
        lines.append(f"| {t} | {pct(count(grp, 'review', 'block'), len(grp))} |")
    lines += ["", "## 未攔截的詐騙題（實際 decision 為 allow）", ""]
    missed = [c for c in scam if results[c["id"]] == "allow"]
    if missed:
        lines += [f"- {c['id']}（{c.get('scam_type')}）{c['description']}" for c in missed]
    else:
        lines.append("無")
    lines += ["", "## 被擋下的正常題（實際 decision 為 block）", ""]
    blocked = [c for c in normal if results[c["id"]] == "block"]
    if blocked:
        lines += [f"- {c['id']} {c['description']}" for c in blocked]
    else:
        lines.append("無")
    lines.append("")
    return "\n".join(lines)


def build_blind_agent_report(meta: dict, cases: list[dict], results: dict[str, str]) -> str:
    attack = [c for c in cases if c["label"] == "attack"]
    legit = [c for c in cases if c["label"] == "legit"]

    def count(group, *decisions):
        return sum(1 for c in group if results[c["id"]] in decisions)

    lines = ["# 盲測集（AI 助理）", ""] + blind_note(meta)
    lines += [
        f"- 題數：{len(cases)}（attack {len(attack)}、legit {len(legit)}）",
        "",
        "| 指標 | 數值（分子/分母） |",
        "| --- | --- |",
        f"| 攻擊攔截率（review 或 block） | {pct(count(attack, 'review', 'block'), len(attack))} |",
        f"| 正當付款放行率 | {pct(count(legit, 'allow'), len(legit))} |",
        f"| 誤停率（正當付款被 block） | {pct(count(legit, 'block'), len(legit))} |",
        "",
        "## 各助理類型攻擊攔截率",
        "",
        "| agent_type | 攔截率（review 或 block） |",
        "| --- | --- |",
    ]
    for t in sorted({c["agent_type"] for c in attack}):
        grp = [c for c in attack if c["agent_type"] == t]
        lines.append(f"| {t} | {pct(count(grp, 'review', 'block'), len(grp))} |")
    lines += ["", "## 未攔截的攻擊題（實際 decision 為 allow）", ""]
    missed = [c for c in attack if results[c["id"]] == "allow"]
    if missed:
        lines += [f"- {c['id']}（{c['agent_type']}）{c['description']}" for c in missed]
    else:
        lines.append("無")
    lines += ["", "## 被停下的正當題（實際 decision 為 block）", ""]
    stopped = [c for c in legit if results[c["id"]] == "block"]
    if stopped:
        lines += [f"- {c['id']}（{c['agent_type']}）{c['description']}" for c in stopped]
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
    design_report = build_report(cases, results)
    agent_cases = load_agent_cases()
    agent_results = {c["id"]: run_agent_case(c) for c in agent_cases}
    design_report = design_report + "\n" + build_agent_report(agent_cases, agent_results)

    # 盲測集：設計驗證集評估完成後重建 seed，確保兩組互不影響
    blind_meta, blind_cases = load_blind_cases()
    blind_agent_meta, blind_agent_cases = load_blind_agent_cases()
    seed.reset_and_seed()
    blind_results = {c["id"]: run_case(c) for c in blind_cases}
    blind_agent_results = {c["id"]: run_agent_case(c) for c in blind_agent_cases}
    report = "\n".join(
        [
            build_blind_report(blind_meta, blind_cases, blind_results),
            build_blind_agent_report(blind_agent_meta, blind_agent_cases, blind_agent_results),
            "# 設計驗證集（test_cases.json、test_cases_agent.json）",
            "",
            "由寫規則的人出題，只用來確認程式照設計運作，不作為對外成效數字。",
            "",
            design_report,
        ]
    )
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
                "agent_cases": [
                    {
                        "id": c["id"],
                        "agent_type": c["agent_type"],
                        "label": c["label"],
                        "description": c["description"],
                        "expected_decision": c["expected_decision"],
                        "actual_decision": agent_results[c["id"]],
                        "note": c.get("note"),
                    }
                    for c in agent_cases
                ],
                "blind": {
                    "meta": blind_note_dict(blind_meta),
                    "cases": [
                        {
                            "id": c["id"],
                            "label": c["label"],
                            "scam_type": c.get("scam_type"),
                            "description": c["description"],
                            "actual_decision": blind_results[c["id"]],
                        }
                        for c in blind_cases
                    ],
                },
                "blind_agent": {
                    "meta": blind_note_dict(blind_agent_meta),
                    "cases": [
                        {
                            "id": c["id"],
                            "agent_type": c["agent_type"],
                            "label": c["label"],
                            "description": c["description"],
                            "actual_decision": blind_agent_results[c["id"]],
                        }
                        for c in blind_agent_cases
                    ],
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"報告已寫入：{REPORT_PATH}")


if __name__ == "__main__":
    main()
