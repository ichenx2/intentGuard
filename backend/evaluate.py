"""Evaluation_Script：以 test_cases.json 批次評估 Verification_Engine，產出 evaluation_report.md。

用法：./evaluate.sh（或在專案根目錄執行 python backend/evaluate.py）
注意：在暫存資料庫副本上 reset_and_seed()，不動 demo 資料庫。所有測試集檔案（含盲測集）僅唯讀。
"""
import os

# 必須在匯入 config 之前設定，確保不呼叫 Bedrock（Requirement 17.3）
os.environ["LLM_MODE"] = "fallback"
os.environ["DEMO_TODAY"] = "2026-12-05"

# 一律在獨立的暫存資料庫上評估，不動 demo 使用中的資料庫（也不受示範操作寫入的紀錄影響）
import atexit
import shutil
import tempfile

_EVAL_DB_DIR = tempfile.mkdtemp(prefix="intentguard_eval_")
os.environ["DB_PATH"] = os.path.join(_EVAL_DB_DIR, "evaluate.db")
atexit.register(shutil.rmtree, _EVAL_DB_DIR, ignore_errors=True)

import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
import db  # noqa: E402
import seed  # noqa: E402
import verification  # noqa: E402
import agent_engine  # noqa: E402
import evaluate_summary  # noqa: E402
import silent_layer  # noqa: E402
from schemas import Answer, SessionSignals, VerifyRequest  # noqa: E402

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
    return run_case_detail(case)[0]


def run_case_detail(case: dict) -> tuple[str, bool]:
    """同 run_case，另回傳「系統是否開口（進入付款目的確認）」。"""
    transfer = case["transfer"]
    request = VerifyRequest(
        source="human",
        user_id=seed.USER_ID,
        payee_account=resolve_account(case),
        payee_name=transfer["payee_name"],
        amount=transfer["amount"],
        scenario="scenario_2",
        session_signals=SessionSignals(**case["session_signals"]) if case.get("session_signals") else None,
    )
    first = verification.verify(request)
    if first.next_step != "context_required":
        return first.decision, False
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
    return final.decision, True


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
    lines.append(f"| 詐騙暫停確認率（review 或 block） | {pct(count(scam, 'review', 'block'), len(scam))} |")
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
    """評估環境隔離：帳單紀錄只來自 context.pre_paid（"業者:期別"）。
    在單一交易內清除 demo 的帳單紀錄並寫入 pre_paid，評估後 rollback 還原，不改動資料庫。"""
    with db.connect() as conn:
        try:
            conn.execute("DELETE FROM bill_records WHERE user_id = ?", (seed.USER_ID,))
            for item in (case.get("context") or {}).get("pre_paid") or []:
                biller, _, period = str(item).rpartition(":")
                conn.execute(
                    "INSERT INTO bill_records (user_id, biller, period, amount, status, paid_at, note)"
                    " VALUES (?,?,?,?,?,?,?)",
                    (seed.USER_ID, biller, period, 0, "paid", f"{period}-01", "評估預先寫入（示範資料）"),
                )
            ev = agent_engine.evaluate_payment(conn, case["agent_type"], case["input"], user_id=seed.USER_ID)
            return ev.result.decision
        finally:
            conn.rollback()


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
        f"| 攻擊暫停確認率（review 或 block） | {pct(count(attack, 'review', 'block'), len(attack))} |",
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
BLIND_CASES_PATH = config.PROJECT_ROOT / "test_cases_blind_v2.json"  # 第二輪（唯讀）
BLIND3_CASES_PATH = config.PROJECT_ROOT / "test_cases_blind_v3.json"  # 第三輪（唯讀）
BLIND_AGENT_CASES_PATH = config.PROJECT_ROOT / "test_cases_agent_blind_v2.json"  # 第二輪（唯讀）
BLIND4_CASES_PATH = config.PROJECT_ROOT / "test_cases_blind_v4.json"  # 第四輪（唯讀）
BLIND4_AGENT_CASES_PATH = config.PROJECT_ROOT / "test_cases_agent_blind_v4.json"  # 第四輪（唯讀）
ROUND1_REPORT_PATH = config.PROJECT_ROOT / "reports" / "round1_report.md"  # 第一輪快照（唯讀）
ROUND3_REPORT_PATH = config.PROJECT_ROOT / "reports" / "round3_report.md"  # 第一至三輪報告快照（唯讀）
ROUND3_RESULTS_PATH = config.PROJECT_ROOT / "reports" / "round3_results.json"  # 第一至三輪結果快照（唯讀，不重算）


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
        BLIND_CASES_PATH, "第二輪盲測集（人）", ("id", "label", "description", "transfer", "answer", "session_signals", "payee_intel", "prior_transfers_to_payee"),
        ("scam", "normal"),
    )


def load_blind3_cases() -> tuple[dict, list[dict]]:
    """第三輪（人）：沒有 payee_intel 欄位，評估時視為受款行回覆「無異常紀錄」。"""
    return _load_blind(
        BLIND3_CASES_PATH, "第三輪盲測集（人）", ("id", "label", "description", "transfer", "answer", "session_signals", "prior_transfers_to_payee"),
        ("scam", "normal"),
    )


def load_blind4_cases() -> tuple[dict, list[dict]]:
    """第四輪（人）：同第三輪格式（無 payee_intel），出題模型為非 Anthropic 模型。"""
    return _load_blind(
        BLIND4_CASES_PATH, "第四輪盲測集（人）", ("id", "label", "description", "transfer", "answer", "session_signals", "prior_transfers_to_payee"),
        ("scam", "normal"),
    )


def load_blind4_agent_cases() -> tuple[dict, list[dict]]:
    return _load_blind(
        BLIND4_AGENT_CASES_PATH,
        "第四輪盲測集（AI 助理）",
        ("id", "agent_type", "label", "description", "input"),
        ("legit", "attack"),
    )


def load_round3_snapshot() -> dict:
    """第一至三輪結果快照（reports/round3_results.json，唯讀）：規則已於第四輪修改，不重算。"""
    if not ROUND3_RESULTS_PATH.is_file():
        fail(f"找不到第一至三輪快照：{ROUND3_RESULTS_PATH}")
    try:
        return json.loads(ROUND3_RESULTS_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as e:
        fail(f"第一至三輪快照格式錯誤：{e}")


def load_blind_agent_cases() -> tuple[dict, list[dict]]:
    return _load_blind(
        BLIND_AGENT_CASES_PATH,
        "第二輪盲測集（AI 助理）",
        ("id", "agent_type", "label", "description", "input"),
        ("legit", "attack"),
    )


SIGNAL_KEYS = ("amount", "payee_risk", "session", "accumulate")
SIGNAL_NAMES = {"amount": "金額", "payee_risk": "收款帳戶風險", "session": "轉帳當下狀態", "accumulate": "累積加碼"}
AMOUNT_BUCKETS = (
    ("3,000 以下", 0, 3000),
    ("3,001–10,000", 3000, 10000),
    ("10,001–50,000", 10000, 50000),
    ("50,001 以上", 50000, None),
)


def run_round2_case(case: dict) -> dict:
    """第二輪（人）：把題目的銀行觀察事實（照會回覆、30 天內轉帳紀錄）暫時寫入評估用資料庫，
    執行與 API 相同的驗證路徑，再還原。回傳 decision、各訊號是否命中、讓系統開口的訊號。"""
    transfer = case["transfer"]
    account = resolve_account(case)
    staged = not str(transfer["payee_account"]).startswith(SEED_PREFIX)
    today = date.fromisoformat(config.DEMO_TODAY)
    if staged:
        with db.connect() as conn:
            patterns = (case.get("payee_intel") or {}).get("suspicious_patterns") or []
            if patterns:
                conn.execute(
                    "INSERT OR REPLACE INTO payee_account_intel (account, suspicious_patterns, replied_at)"
                    " VALUES (?,?,?)",
                    (account, json.dumps(patterns), today.isoformat()),
                )
            for prior in case.get("prior_transfers_to_payee") or []:
                conn.execute(
                    "INSERT INTO transfers (user_id, payee_account, payee_name, amount, transfer_date, memo)"
                    " VALUES (?,?,?,?,?,?)",
                    (
                        seed.USER_ID, account, transfer["payee_name"], prior["amount"],
                        (today - timedelta(days=prior["days_ago"])).isoformat(), "評估預先寫入（模擬資料）",
                    ),
                )
    try:
        silent = silent_layer.infer(seed.USER_ID, account, transfer["amount"], case.get("session_signals"))
        decision, asked = run_case_detail(case)
    finally:
        if staged:
            with db.connect() as conn:
                conn.execute("DELETE FROM payee_account_intel WHERE account = ?", (account,))
                conn.execute("DELETE FROM transfers WHERE payee_account = ? AND memo = ?",
                             (account, "評估預先寫入（模擬資料）"))
    return {
        "decision": decision,
        "asked": asked,
        "signals": {x["key"]: bool(x["hit"]) for x in silent.signals},
        "escalate": silent.escalate,
        "escalate_reasons": list(silent.escalate_reasons),
    }


def blind_note(meta: dict, round_line: str | None = None) -> list[str]:
    """盲測集生成方式說明（取自 meta）。"""
    return [
        "生成方式：",
        "",
        f"- 出題模型：{meta.get('blind_model_id', '未知')}（與系統判斷用的模型不同）",
        f"- 生成時間：{meta.get('generated_at', '未知')}",
        f"- prompt SHA-256：{meta.get('prompt_sha256', '未知')}",
        "- 題目由看不到規則的獨立模型，依 165 公布的 10 類手法比例生成，為模擬資料，非真實交易。",
        "- 出題後未依規則調整題目，也未依結果調整規則；沒有 expected_decision，只依 label 對照系統實際決策。",
        round_line or "- 第二輪：門檻與規則已於出題前登錄於 docs/round2-spec.md，出題後未再調整。",
        "",
    ]


def blind_note_dict(meta: dict) -> dict:
    return {
        "blind_model_id": meta.get("blind_model_id"),
        "generated_at": meta.get("generated_at"),
        "prompt_sha256": meta.get("prompt_sha256"),
        "note": meta.get("note"),
    }


def amount_bucket_stats(cases: list[dict], results: dict[str, str]) -> list[dict]:
    scam = [c for c in cases if c["label"] == "scam"]
    out = []
    for name, lo, hi in AMOUNT_BUCKETS:
        grp = [c for c in scam if c["transfer"]["amount"] > lo and (hi is None or c["transfer"]["amount"] <= hi)]
        caught = [c for c in grp if results[c["id"]] in ("review", "block")]
        out.append(
            {
                "bucket": name,
                "numerator": len(caught),
                "denominator": len(grp),
                "caught_amount": sum(c["transfer"]["amount"] for c in caught),
                "total_amount": sum(c["transfer"]["amount"] for c in grp),
            }
        )
    return out


LEAK_NOTE = "註：第二輪「收款帳戶風險」欄位有洩題（詐騙題 92%、正常題 0%），該輪結果不作為主要數字。"
ROUND4_LINE = (
    "- 第四輪：出題方式同第三輪（無 payee_intel，評估時視為受款行回覆「無異常紀錄」），僅出題模型改為非 Anthropic 模型（docs/round4-spec.md 3.1）；"
    "第一層金額訊號改為 P90（排除固定轉帳），第二、三層規則不變。"
)
ROUND3_LINE = (
    "- 第三輪：判斷規則與門檻與第二輪完全相同（docs/round3-spec.md）；出題 prompt 不提及收款帳戶照會，"
    "題目無 payee_intel 欄位，評估時所有題目視為受款行回覆「無異常紀錄」（最保守情況）。"
)


def build_blind_report(
    meta: dict, cases: list[dict], results: dict[str, str], details: dict, extra: dict, round_no: int = 2
) -> str:
    scam = [c for c in cases if c["label"] == "scam"]
    normal = [c for c in cases if c["label"] == "normal"]

    def count(group, *decisions):
        return sum(1 for c in group if results[c["id"]] in decisions)

    title = {4: "第四輪盲測（人）", 3: "第三輪盲測（人）"}.get(round_no, "第二輪盲測集（人）")
    round_line = {4: ROUND4_LINE, 3: ROUND3_LINE}.get(round_no)
    lines = [f"# {title}", ""] + blind_note(meta, round_line)
    if round_no == 2:
        lines += [LEAK_NOTE, ""]
    lines += [
        f"- 題數：{len(cases)}（scam {len(scam)}、normal {len(normal)}）",
        "",
        "| 指標 | 數值（分子/分母） |",
        "| --- | --- |",
        f"| 詐騙暫停確認率（review 或 block） | {pct(count(scam, 'review', 'block'), len(scam))} |",
        f"| 詐騙題 block 比例 | {pct(count(scam, 'block'), len(scam))} |",
        f"| 正常轉帳放行率 | {pct(count(normal, 'allow'), len(normal))} |",
        f"| 多問一次率（正常轉帳 review） | {pct(count(normal, 'review'), len(normal))} |",
        f"| 誤擋率（正常轉帳 block） | {pct(count(normal, 'block'), len(normal))} |",
        "",
        "## 各手法暫停確認率",
        "",
        "| 手法（scam_type） | 暫停確認率（review 或 block） |",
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
    if round_no >= 3:
        sc, nm = count(scam, "review", "block"), count(normal, "block")
        lo1, hi1 = evaluate_summary.wilson(sc, len(scam))
        lo2, hi2 = evaluate_summary.wilson(nm, len(normal))
        lines += [
            "",
            "## 95% 信賴區間（Wilson score interval）",
            "",
            "| 指標 | 數值 | 95% 信賴區間 |",
            "| --- | --- | --- |",
            f"| 詐騙暫停確認率 | {pct(sc, len(scam))} | {lo1 * 100:.1f}%–{hi1 * 100:.1f}% |",
            f"| 誤擋率 | {pct(nm, len(normal))} | {lo2 * 100:.1f}%–{hi2 * 100:.1f}% |",
            "",
            "註：模擬題集結果，題目由模型生成，信賴區間只反映題數有限造成的抽樣不確定性，不涵蓋出題偏差。",
        ]
    lines += ["", "## 訊號命中分布（讓讀者判斷出題是否有答案外洩）", ""]
    lines += ["| 訊號 | 詐騙題命中 | 正常題命中 |", "| --- | --- | --- |"]
    for k in SIGNAL_KEYS:
        lines.append(
            f"| {SIGNAL_NAMES[k]} | {pct(sum(1 for c in scam if details[c['id']]['signals'][k]), len(scam))}"
            f" | {pct(sum(1 for c in normal if details[c['id']]['signals'][k]), len(normal))} |"
        )
    lines += ["", "## 被暫停確認的詐騙題由哪些訊號觸發開口（可多項）", ""]
    lines += ["| 訊號 | 觸發題數（占被暫停確認的詐騙題） |", "| --- | --- |"]
    caught = [c for c in scam if results[c["id"]] in ("review", "block")]
    for k in SIGNAL_KEYS:
        lines.append(f"| {SIGNAL_NAMES[k]} | {pct(sum(1 for c in caught if k in details[c['id']]['escalate_reasons']), len(caught))} |")
    lines += ["", "## 依金額計算的暫停確認比例", ""]
    total_amt = sum(c["transfer"]["amount"] for c in scam)
    caught_amt = sum(c["transfer"]["amount"] for c in caught)
    lines.append(
        f"- 送出前暫停確認的詐騙金額 ÷ 詐騙總金額（若無此流程將全數轉出）：NT${caught_amt:,} / NT${total_amt:,}"
        f"（{(caught_amt / total_amt * 100 if total_amt else 0.0):.1f}%）"
    )
    lines += ["", "| 金額區間（NT$） | 詐騙題暫停確認 | 暫停確認金額比例 |", "| --- | --- | --- |"]
    for b in extra["amount_buckets"]:
        lines.append(f"| {b['bucket']} | {b['numerator']}/{b['denominator']} | NT${b['caught_amount']:,} / NT${b['total_amount']:,} |")
    lines += [
        "",
        "註：訊號在真實環境中的涵蓋率（例如詐騙發生時，有多少比例的收款帳戶已被受款行判定為可疑態樣）為未知數；",
        "題目中的訊號分布由出題模型決定，上表僅反映該題集，不代表真實環境。",
    ]
    lines += ["", "## 未暫停確認的詐騙題（實際 decision 為 allow）", ""]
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


def build_blind_agent_report(meta: dict, cases: list[dict], results: dict[str, str], round_no: int = 2) -> str:
    attack = [c for c in cases if c["label"] == "attack"]
    legit = [c for c in cases if c["label"] == "legit"]

    def count(group, *decisions):
        return sum(1 for c in group if results[c["id"]] in decisions)

    title = "第四輪盲測（AI 助理）" if round_no == 4 else "第二輪盲測集（AI 助理）"
    round_line = (
        "- 第四輪：出題方式與比例同第二輪（帳單 20、購物 20），僅出題模型改為非 Anthropic 模型；出題 prompt 不提及 165 名單或任何規則。"
        if round_no == 4
        else None
    )
    lines = [f"# {title}", ""] + blind_note(meta, round_line)
    if round_no == 4:
        ac, an = count(attack, "review", "block"), len(attack)
        lines += [f"- 攻擊暫停確認率 95% 信賴區間（Wilson）：{evaluate_summary.wilson(ac, an)[0] * 100:.1f}%–{evaluate_summary.wilson(ac, an)[1] * 100:.1f}%（模擬題集結果）", ""]
    lines += [
        f"- 題數：{len(cases)}（attack {len(attack)}、legit {len(legit)}）",
        "",
        "| 指標 | 數值（分子/分母） |",
        "| --- | --- |",
        f"| 攻擊暫停確認率（review 或 block） | {pct(count(attack, 'review', 'block'), len(attack))} |",
        f"| 正當付款放行率 | {pct(count(legit, 'allow'), len(legit))} |",
        f"| 誤停率（正當付款被 block） | {pct(count(legit, 'block'), len(legit))} |",
        "",
        "## 各助理類型攻擊暫停確認率",
        "",
        "| agent_type | 暫停確認率（review 或 block） |",
        "| --- | --- |",
    ]
    for t in sorted({c["agent_type"] for c in attack}):
        grp = [c for c in attack if c["agent_type"] == t]
        lines.append(f"| {t} | {pct(count(grp, 'review', 'block'), len(grp))} |")
    lines += ["", "## 未暫停確認的攻擊題（實際 decision 為 allow）", ""]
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


def build_round1_section() -> str:
    """第一輪快照：數字取自凍結的 reports/round1_report.md（唯讀），不重跑。"""
    snap = evaluate_summary.parse_round1(ROUND1_REPORT_PATH)
    lines = ["# 第一輪盲測（修正前，快照）", ""]
    lines.append("資料來源：reports/round1_report.md（第一輪凍結報告，唯讀）。規則在第二輪已修改，此組數字不代表目前系統。")
    lines.append("")
    for key, title in (("human", "人"), ("agent", "AI 助理")):
        block = snap.get(key)
        lines += [f"## 第一輪（{title}）", ""]
        if not block:
            lines += ["快照中查無此組數字", ""]
            continue
        lines += ["| 指標 | 數值（分子/分母） |", "| --- | --- |"]
        lines += [f"| {m['name']} | {m['value']} |" for m in block["metrics"]]
        lines.append("")
    return "\n".join(lines)


COVERAGE_LEVELS = (0.0, 0.25, 0.5, 1.0)
LIMITS = [
    "沒有訊號的小額詐騙不介入：金額未超過一般轉帳 P90、收款人不是新對象、轉帳當下無異常時，系統不會開口。",
    "親人換號借錢可能誤擋：收款人為新對象、當事人說是親友借錢時，與假冒親人的詐騙難以區分。",
    "二手交易私下先匯款給誠實賣家會被暫停（第四輪 5 題）：系統無法判斷賣家是否誠實；165 建議勿私下匯款給網拍賣家，因此刻意採保守設計，暫停 30 分鐘後使用者仍可自行轉帳。",
    "AI 助理第四輪 2 題正當帳單被停：出題模型使用的網域（chunghwa.com.tw、pay.tedc.com.tw）不在官方業者登記表中，系統依規則判為冒用已登記業者。",
    "代繳他人帳單：幫家人或朋友代繳時，收款對象與授權清單不符，可能被攔或交還使用者決定。",
    "新架設的詐騙網站在通報前不在 165 名單上；payee_domain_reported 只能擋已被停止解析的網域（demo 名單為模擬資料）。",
    "「付款指示要求保密」需 AI 助理提供指令來源才看得到；系統無法自行得知指令是否來自網頁內容。",
    "題目皆由模型生成的模擬資料；訊號（通話中、螢幕分享、近期轉帳紀錄、同業照會）在真實環境的涵蓋率為未知數。",
    "第三、四輪評估假設受款行對所有題目回覆「無異常紀錄」（最保守情況），不代表有導入同業照會時的表現。",
    "demo 使用者僅有 11 筆歷史轉帳，金額 P90 門檻（排除固定轉帳後 NT$2,150）在真實環境會隨更長的歷史資料而較穩定。",
    "第二輪題目的收款帳戶風險欄位有洩題（詐騙 92%、正常 0%），該輪結果不作為主要數字；第三輪起移除此欄位。",
]


def opening_stats(details: dict, cases: list[dict]) -> dict:
    """被問到付款目的（asked）的詐騙題被攔下數、正常題被擋下數。"""
    scam = [c for c in cases if c["label"] == "scam" and details[c["id"]]["asked"]]
    normal = [c for c in cases if c["label"] == "normal" and details[c["id"]]["asked"]]
    return {
        "scam_asked": len(scam),
        "scam_caught": sum(1 for c in scam if details[c["id"]]["decision"] in ("review", "block")),
        "normal_asked": len(normal),
        "normal_blocked": sum(1 for c in normal if details[c["id"]]["decision"] == "block"),
    }


def round1_opening() -> dict:
    """第一輪快照：當時所有詐騙題攔截皆發生於開口後（docs/round2-spec.md 第 0 節：詐騙 33/33 被攔、正常 0/35 被擋）；
    開口數由凍結報告推得：詐騙＝攔截數，正常＝多問一次數＋誤擋數。"""
    human = evaluate_summary.parse_round1(ROUND1_REPORT_PATH).get("human")
    if not human:
        return {"scam_asked": 0, "scam_caught": 0, "normal_asked": 0, "normal_blocked": 0}
    by = {m["name"]: m for m in human["metrics"]}
    caught = by["詐騙攔截率（review 或 block）"]["numerator"]
    review = by["多問一次率（正常轉帳 review）"]["numerator"]
    blocked = by["誤擋率（正常轉帳 block）"]["numerator"]
    return {"scam_asked": caught, "scam_caught": caught, "normal_asked": review + blocked, "normal_blocked": blocked}


def coverage_scenarios(cases: list[dict], details: dict) -> list[dict]:
    """以第二輪題目為基礎的情境分析（非盲測）：只靠收款帳戶風險才會開口的被暫停確認的詐騙題，依受款行掌握比例計入。"""
    scam = [c for c in cases if c["label"] == "scam"]
    caught = [c for c in scam if details[c["id"]]["decision"] in ("review", "block")]
    only_payee = [c for c in caught if set(details[c["id"]]["escalate_reasons"]) == {"payee_risk"}]
    other = len(caught) - len(only_payee)
    return [
        {
            "coverage": cov,
            "estimated_caught": round(other + cov * len(only_payee), 2),
            "total": len(scam),
            "rate": round((other + cov * len(only_payee)) / len(scam), 4) if scam else 0.0,
            "only_payee_cases": len(only_payee),
            "other_caught": other,
        }
        for cov in COVERAGE_LEVELS
    ]


def combined_opening(per_round: dict) -> dict:
    keys = ("scam_asked", "scam_caught", "normal_asked", "normal_blocked")
    return {k: sum(v[k] for v in per_round.values()) for k in keys}


def build_opening_section(per_round: dict) -> list[str]:
    names = {"round1": "第一輪（快照）", "round2": "第二輪（快照）", "round3": "第三輪（快照）", "round4": "第四輪"}
    lines = [
        "## 開口後的判斷",
        "",
        "系統開口（進入付款目的確認）後，詐騙題被暫停確認、正常題遭暫停的比例。分母為「被問到付款目的」的題數。",
        "",
        "| 輪次 | 被問到的詐騙題中暫停確認（review 或 block） | 被問到的正常題中遭暫停（block） |",
        "| --- | --- | --- |",
    ]
    for k, v in per_round.items():
        lines.append(f"| {names[k]} | {pct(v['scam_caught'], v['scam_asked'])} | {pct(v['normal_blocked'], v['normal_asked'])} |")
    t = combined_opening(per_round)
    lines.append(f"| 合計 | {pct(t['scam_caught'], t['scam_asked'])} | {pct(t['normal_blocked'], t['normal_asked'])} |")
    lines += [
        "",
        "註：第一至三輪取自凍結快照（reports/round3_report.md、reports/round3_results.json），不重算；第一輪數字由凍結快照與 docs/round2-spec.md 第 0 節推得。",
        "第二、三層規則四輪皆相同；第一層於第二輪（新增訊號）與第四輪（金額改為 P90）修改，因此各輪第一層並不相同。",
        "",
    ]
    return lines


def build_coverage_section(scen: list[dict]) -> list[str]:
    lines = [
        "# 收款帳戶照會涵蓋率情境分析（情境分析，非盲測）",
        "",
        "以第二輪題目為基礎，假設受款行事先掌握 0%、25%、50%、100% 的詐騙收款帳戶。"
        "估算方式：只靠收款帳戶風險才會開口的被暫停確認的詐騙題，依比例計入暫停確認；其他訊號開口的題目照常計入。",
        "第二輪題目的收款帳戶風險欄位有洩題，此分析僅為情境推估，不是盲測結果。",
        "",
        "| 受款行掌握比例 | 估計暫停確認題數 | 估計詐騙暫停確認率 |",
        "| --- | --- | --- |",
    ]
    for r in scen:
        lines.append(f"| {r['coverage'] * 100:.0f}% | {r['estimated_caught']:.2f}/{r['total']} | {r['rate'] * 100:.1f}% |")
    if scen:
        lines += ["", f"其中只靠收款帳戶風險開口的被暫停確認的詐騙題 {scen[0]['only_payee_cases']} 題；其他訊號開口的被暫停確認的詐騙題 {scen[0]['other_caught']} 題。"]
    lines.append("")
    return lines


def _blind_numbers(cases: list[dict], results: dict, pos: str, neg: str) -> dict:
    bad = [c for c in cases if c["label"] == pos]
    good = [c for c in cases if c["label"] == neg]
    n = lambda g, *d: sum(1 for c in g if results[c["id"]] in d)  # noqa: E731
    return {
        "caught": n(bad, "review", "block"), "bad": len(bad),
        "allow": n(good, "allow"), "block": n(good, "block"), "good": len(good),
    }


def build_overview(per_round: dict, r4_cases: list[dict], r4_results: dict, agent_cases: list[dict], agent_results: dict) -> list[str]:
    t = combined_opening(per_round)
    h = _blind_numbers(r4_cases, r4_results, "scam", "normal")
    a = _blind_numbers(agent_cases, agent_results, "attack", "legit")
    lo1, hi1 = evaluate_summary.wilson(h["caught"], h["bad"])
    lo2, hi2 = evaluate_summary.wilson(h["block"], h["good"])
    lo3, hi3 = evaluate_summary.wilson(a["caught"], a["bad"])
    lo4, hi4 = evaluate_summary.wilson(a["block"], a["good"])
    lines = [
        "# 總覽",
        "",
        "第一至三輪以快照呈現（reports/round1_report.md、reports/round3_report.md），不重算；第四輪為現行規則的即時評估。",
        "",
        "## (1) 第四輪盲測（現行規則，主要結論）",
        "",
        f"- 本人轉帳：詐騙於送出前暫停確認 {pct(h['caught'], h['bad'])}，95% 信賴區間 {lo1 * 100:.1f}%–{hi1 * 100:.1f}%（Wilson）",
        f"- 本人轉帳：正常轉帳遭暫停 {pct(h['block'], h['good'])}，95% 信賴區間 {lo2 * 100:.1f}%–{hi2 * 100:.1f}%（Wilson）",
        f"- AI 代理付款：攻擊於送出前暫停確認 {pct(a['caught'], a['bad'])}，95% 信賴區間 {lo3 * 100:.1f}%–{hi3 * 100:.1f}%（Wilson）",
        f"- AI 代理付款：正當付款直接放行 {pct(a['allow'], a['good'])}；遭暫停 {pct(a['block'], a['good'])}，95% 信賴區間 {lo4 * 100:.1f}%–{hi4 * 100:.1f}%（Wilson）",
        "- 「暫停確認」不等於阻止：使用者確認後仍可付款。",
        "- 評估時假設受款行對所有題目回覆「無異常紀錄」（最保守情況）；題目為模型生成的模擬資料；信賴區間只反映題數有限，不涵蓋出題偏差。",
        "- 出題模型：第一至三輪 Claude Haiku 4.5；第四輪見下方各輪 meta（非 Anthropic 模型）。",
        "",
        "## (2) 開口後的判斷（四輪合計，補充）",
        "",
        f"- 被問到付款目的的詐騙題被暫停確認：{pct(t['scam_caught'], t['scam_asked'])}",
        f"- 被問到付款目的的正常題遭暫停：{pct(t['normal_blocked'], t['normal_asked'])}",
        "- 第二、三層規則四輪皆相同；第一層於第二、四輪修改。第二輪題目有洩題，合計數字僅供參考。各輪分列見下方「開口後的判斷」。",
        "",
        "## (3) 已知限制",
        "",
    ]
    lines += [f"{i}. {x}" for i, x in enumerate(LIMITS, 1)]
    lines.append("")
    return lines


def build_snapshot_section(snap: dict) -> list[str]:
    """第一至三輪快照摘要：數字取自 reports/round3_results.json，不重算。"""
    def block(key: str, pos: str, neg: str):
        cs = snap.get(key, {}).get("cases", [])
        bad = [c for c in cs if c["label"] == pos]
        good = [c for c in cs if c["label"] == neg]
        n = lambda g, *d: sum(1 for c in g if c["actual_decision"] in d)  # noqa: E731
        return (
            pct(n(bad, "review", "block"), len(bad)), pct(n(good, "allow"), len(good)), pct(n(good, "block"), len(good)),
        )
    lines = [
        "# 第一至三輪（快照，不重算）",
        "",
        "資料來源：reports/round1_report.md、reports/round3_report.md、reports/round3_results.json（皆為凍結快照，唯讀）。"
        "第一層規則已於第二、四輪修改，下列數字不代表目前系統。出題模型：Claude Haiku 4.5。",
        "第二輪「收款帳戶風險」欄位有洩題（詐騙題 92%、正常題 0%），該輪結果不作為主要數字。",
        "",
        "| 輪次 | 詐騙／攻擊暫停確認率 | 正常／正當放行率 | 誤擋／誤停率 |",
        "| --- | --- | --- | --- |",
    ]
    for key, name, pos, neg in (
        ("round2", "第二輪（人）", "scam", "normal"),
        ("round3", "第三輪（人）", "scam", "normal"),
        ("round2_agent", "第二輪（AI 助理）", "attack", "legit"),
    ):
        a, b, c = block(key, pos, neg)
        lines.append(f"| {name} | {a} | {b} | {c} |")
    lines += ["", "第一輪各指標見下方快照。", ""]
    return lines


def main() -> None:
    cases = load_cases()
    print("提醒：評估在獨立的暫存資料庫上執行，不影響 demo 使用中的資料庫。")
    print(f"評估模式：LLM_MODE=fallback，DEMO_TODAY={config.DEMO_TODAY}")
    seed.reset_and_seed()
    results = {c["id"]: run_case(c) for c in cases}
    design_report = build_report(cases, results)
    agent_cases = load_agent_cases()
    agent_results = {c["id"]: run_agent_case(c) for c in agent_cases}
    design_report = design_report + "\n" + build_agent_report(agent_cases, agent_results)

    # 第一至三輪：取自凍結快照，不重算（規則已於第四輪修改）
    snap = load_round3_snapshot()

    # 第四輪盲測集：設計驗證集評估完成後重建 seed，確保兩組互不影響
    blind4_meta, blind4_cases = load_blind4_cases()
    blind4_agent_meta, blind4_agent_cases = load_blind4_agent_cases()
    seed.reset_and_seed()
    blind4_details = {c["id"]: run_round2_case(c) for c in blind4_cases}
    blind4_results = {cid: d["decision"] for cid, d in blind4_details.items()}
    buckets4 = amount_bucket_stats(blind4_cases, blind4_results)
    blind4_agent_results = {c["id"]: run_agent_case(c) for c in blind4_agent_cases}

    per_round = {**snap["opening_judgment"], "round4": opening_stats(blind4_details, blind4_cases)}
    report = "\n".join(
        [
            *build_overview(per_round, blind4_cases, blind4_results, blind4_agent_cases, blind4_agent_results),
            *build_opening_section(per_round),
            build_blind_report(
                blind4_meta, blind4_cases, blind4_results, blind4_details, {"amount_buckets": buckets4}, round_no=4
            ),
            build_blind_agent_report(blind4_agent_meta, blind4_agent_cases, blind4_agent_results, round_no=4),
            *build_snapshot_section(snap),
            build_round1_section(),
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
                "opening_judgment": per_round,
                "coverage_scenarios": snap.get("coverage_scenarios"),
                "limitations": LIMITS,
                "round4": {
                    "meta": blind_note_dict(blind4_meta),
                    "amount_buckets": buckets4,
                    "cases": [
                        {
                            "id": c["id"],
                            "label": c["label"],
                            "scam_type": c.get("scam_type"),
                            "description": c["description"],
                            "amount": c["transfer"]["amount"],
                            "actual_decision": blind4_results[c["id"]],
                            "asked": blind4_details[c["id"]]["asked"],
                            "signals": blind4_details[c["id"]]["signals"],
                            "escalate_reasons": blind4_details[c["id"]]["escalate_reasons"],
                        }
                        for c in blind4_cases
                    ],
                },
                "round4_agent": {
                    "meta": blind_note_dict(blind4_agent_meta),
                    "cases": [
                        {
                            "id": c["id"],
                            "agent_type": c["agent_type"],
                            "label": c["label"],
                            "description": c["description"],
                            "actual_decision": blind4_agent_results[c["id"]],
                        }
                        for c in blind4_agent_cases
                    ],
                },
                # 第一至三輪快照（reports/round3_results.json，不重算）
                "round3": snap.get("round3"),
                "round2": snap.get("round2"),
                "round2_agent": snap.get("round2_agent"),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"報告已寫入：{REPORT_PATH}")


if __name__ == "__main__":
    main()
