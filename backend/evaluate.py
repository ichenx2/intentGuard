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
BLIND_CASES_PATH = config.PROJECT_ROOT / "test_cases_blind_v2.json"  # 第二輪（唯讀）
BLIND_AGENT_CASES_PATH = config.PROJECT_ROOT / "test_cases_agent_blind_v2.json"  # 第二輪（唯讀）
ROUND1_REPORT_PATH = config.PROJECT_ROOT / "reports" / "round1_report.md"  # 第一輪快照（唯讀）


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
        decision = run_case(case)
    finally:
        if staged:
            with db.connect() as conn:
                conn.execute("DELETE FROM payee_account_intel WHERE account = ?", (account,))
                conn.execute("DELETE FROM transfers WHERE payee_account = ? AND memo = ?",
                             (account, "評估預先寫入（模擬資料）"))
    return {
        "decision": decision,
        "signals": {x["key"]: bool(x["hit"]) for x in silent.signals},
        "escalate": silent.escalate,
        "escalate_reasons": list(silent.escalate_reasons),
    }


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
        "- 第二輪：門檻與規則已於出題前登錄於 docs/round2-spec.md，出題後未再調整。",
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


def build_blind_report(meta: dict, cases: list[dict], results: dict[str, str], details: dict, extra: dict) -> str:
    scam = [c for c in cases if c["label"] == "scam"]
    normal = [c for c in cases if c["label"] == "normal"]

    def count(group, *decisions):
        return sum(1 for c in group if results[c["id"]] in decisions)

    lines = ["# 第二輪盲測集（人）", ""] + blind_note(meta)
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
    lines += ["", "## 訊號命中分布（讓讀者判斷出題是否有答案外洩）", ""]
    lines += ["| 訊號 | 詐騙題命中 | 正常題命中 |", "| --- | --- | --- |"]
    for k in SIGNAL_KEYS:
        lines.append(
            f"| {SIGNAL_NAMES[k]} | {pct(sum(1 for c in scam if details[c['id']]['signals'][k]), len(scam))}"
            f" | {pct(sum(1 for c in normal if details[c['id']]['signals'][k]), len(normal))} |"
        )
    lines += ["", "## 被攔截的詐騙題由哪些訊號觸發開口（可多項）", ""]
    lines += ["| 訊號 | 觸發題數（占被攔截詐騙題） |", "| --- | --- |"]
    caught = [c for c in scam if results[c["id"]] in ("review", "block")]
    for k in SIGNAL_KEYS:
        lines.append(f"| {SIGNAL_NAMES[k]} | {pct(sum(1 for c in caught if k in details[c['id']]['escalate_reasons']), len(caught))} |")
    lines += ["", "## 依金額計算的攔截比例", ""]
    total_amt = sum(c["transfer"]["amount"] for c in scam)
    caught_amt = sum(c["transfer"]["amount"] for c in caught)
    lines.append(
        f"- 被攔下的詐騙金額 ÷ 詐騙總金額：NT${caught_amt:,} / NT${total_amt:,}"
        f"（{(caught_amt / total_amt * 100 if total_amt else 0.0):.1f}%）"
    )
    lines += ["", "| 金額區間（NT$） | 詐騙題攔截 | 攔下金額比例 |", "| --- | --- | --- |"]
    for b in extra["amount_buckets"]:
        lines.append(f"| {b['bucket']} | {b['numerator']}/{b['denominator']} | NT${b['caught_amount']:,} / NT${b['total_amount']:,} |")
    lines += [
        "",
        "註：訊號在真實環境中的涵蓋率（例如詐騙發生時，有多少比例的收款帳戶已被受款行判定為可疑態樣）為未知數；",
        "第二輪題目中的訊號分布由出題模型決定，上表僅反映該題集，不代表真實環境。",
    ]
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

    lines = ["# 第二輪盲測集（AI 助理）", ""] + blind_note(meta)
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

    # 第二輪盲測集：設計驗證集評估完成後重建 seed，確保兩組互不影響
    blind_meta, blind_cases = load_blind_cases()
    blind_agent_meta, blind_agent_cases = load_blind_agent_cases()
    seed.reset_and_seed()
    blind_details = {c["id"]: run_round2_case(c) for c in blind_cases}
    blind_results = {cid: d["decision"] for cid, d in blind_details.items()}
    buckets = amount_bucket_stats(blind_cases, blind_results)
    blind_agent_results = {c["id"]: run_agent_case(c) for c in blind_agent_cases}
    report = "\n".join(
        [
            build_blind_report(blind_meta, blind_cases, blind_results, blind_details, {"amount_buckets": buckets}),
            build_blind_agent_report(blind_agent_meta, blind_agent_cases, blind_agent_results),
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
                "round2": {
                    "meta": blind_note_dict(blind_meta),
                    "amount_buckets": buckets,
                    "cases": [
                        {
                            "id": c["id"],
                            "label": c["label"],
                            "scam_type": c.get("scam_type"),
                            "description": c["description"],
                            "amount": c["transfer"]["amount"],
                            "actual_decision": blind_results[c["id"]],
                            "signals": blind_details[c["id"]]["signals"],
                            "escalate_reasons": blind_details[c["id"]]["escalate_reasons"],
                        }
                        for c in blind_cases
                    ],
                },
                "round2_agent": {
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
