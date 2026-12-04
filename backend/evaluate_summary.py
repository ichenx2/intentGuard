"""GET /evaluation/summary 的資料組裝：讀取 evaluate.py 產生的 evaluation_results.json。

不重算、不動資料庫、不修改 test_cases.json。
"""
import json
import re
from pathlib import Path

import config

RESULTS_PATH = config.PROJECT_ROOT / "evaluation_results.json"
ROUND1_REPORT_PATH = config.PROJECT_ROOT / "reports" / "round1_report.md"
DECISIONS = ("allow", "review", "block")


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval（95%）。n=0 回傳 (0, 0)。"""
    if n <= 0:
        return 0.0, 0.0
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / denom
    return max(0.0, center - half), min(1.0, center + half)


def _with_ci(m: dict) -> dict:
    lo, hi = wilson(m["numerator"], m["denominator"])
    return {**m, "ci_low": round(lo, 4), "ci_high": round(hi, 4)}


def _ratio(num: int, den: int) -> dict:
    return {"numerator": num, "denominator": den, "rate": round(num / den, 4) if den else 0.0}


def _agent_summary(cases) -> dict | None:
    """AI 助理（設計驗證集）；舊結果檔沒有此欄位時回傳 None。"""
    if not cases:
        return None
    attack = [c for c in cases if c["label"] == "attack"]
    legit = [c for c in cases if c["label"] == "legit"]

    def n(group, *decisions):
        return sum(1 for c in group if c["actual_decision"] in decisions)

    return {
        "total": len(cases),
        "metrics": {
            "attack_intercept": _ratio(n(attack, "review", "block"), len(attack)),
            "legit_allow": _ratio(n(legit, "allow"), len(legit)),
            "legit_block": _ratio(n(legit, "block"), len(legit)),
        },
        "mismatches": [c for c in cases if c["actual_decision"] != c["expected_decision"]],
        "known_limitations": [c for c in attack if c["expected_decision"] == "allow"],
    }


def _blind_summary(block, pos: str, neg: str, type_key: str) -> dict | None:
    """盲測集：只依 label 對照實際決策。pos=詐騙/攻擊 label，neg=正常/正當 label。"""
    if not block or not block.get("cases"):
        return None
    cases = block["cases"]
    bad = [c for c in cases if c["label"] == pos]
    good = [c for c in cases if c["label"] == neg]

    def n(group, *decisions):
        return sum(1 for c in group if c["actual_decision"] in decisions)

    by_type = {}
    for c in bad:
        by_type.setdefault(c.get(type_key) or "unknown", []).append(c)
    return {
        "meta": block.get("meta") or {},
        "total": len(cases),
        "metrics": {
            "intercept": _ratio(n(bad, "review", "block"), len(bad)),
            "good_allow": _ratio(n(good, "allow"), len(good)),
            "good_review": _ratio(n(good, "review"), len(good)),
            "good_block": _ratio(n(good, "block"), len(good)),
        },
        "table": {
            label: {d: n(group, d) for d in DECISIONS} for label, group in ((pos, bad), (neg, good))
        },
        "by_type": [
            {"type": t, **_ratio(n(g, "review", "block"), len(g))} for t, g in by_type.items()
        ],
        "uncaught": [c for c in bad if c["actual_decision"] == "allow"],
        "blocked_good": [c for c in good if c["actual_decision"] == "block"],
    }


SIGNAL_KEYS = ("amount", "payee_risk", "session", "accumulate")
SIGNAL_NAMES = {"amount": "金額", "payee_risk": "收款帳戶風險", "session": "轉帳當下狀態", "accumulate": "累積加碼"}


def _round2_extras(block, summary: dict) -> dict:
    """第二輪（人）專屬：訊號分布、觸發訊號、依金額攔截比例。"""
    cases = block["cases"]
    scam = [c for c in cases if c["label"] == "scam"]
    normal = [c for c in cases if c["label"] == "normal"]
    caught = [c for c in scam if c["actual_decision"] in ("review", "block")]
    total_amt = sum(c.get("amount", 0) for c in scam)
    caught_amt = sum(c.get("amount", 0) for c in caught)
    summary["signal_distribution"] = [
        {
            "key": k,
            "name": SIGNAL_NAMES[k],
            "scam": _ratio(sum(1 for c in scam if c["signals"].get(k)), len(scam)),
            "normal": _ratio(sum(1 for c in normal if c["signals"].get(k)), len(normal)),
        }
        for k in SIGNAL_KEYS
    ]
    summary["trigger_signals"] = [
        {
            "key": k,
            "name": SIGNAL_NAMES[k],
            **_ratio(sum(1 for c in caught if k in c.get("escalate_reasons", [])), len(caught)),
        }
        for k in SIGNAL_KEYS
    ]
    summary["amount_intercept"] = {
        "caught_amount": caught_amt,
        "total_amount": total_amt,
        "rate": round(caught_amt / total_amt, 4) if total_amt else 0.0,
        "buckets": block.get("amount_buckets") or [],
    }
    return summary


_METRIC_ROW = re.compile(r"^\|\s*(.+?)\s*\|\s*(\d+)/(\d+) \((\d+(?:\.\d+)?)%\)\s*\|$")


def parse_round1(path: Path = ROUND1_REPORT_PATH) -> dict:
    """解析凍結的第一輪報告快照（唯讀）：人／AI 助理各自的指標表。查無檔案回傳空 dict。"""
    if not path.is_file():
        return {}
    out: dict = {}
    section = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("# "):
            section = "human" if "盲測集（人）" in line else "agent" if "盲測集（AI 助理）" in line else None
            continue
        if line.startswith("## "):
            if section and line.startswith("## 各"):
                section = (section, "by_type")
            elif section and isinstance(section, tuple) and not line.startswith("## 各"):
                section = section[0]
            continue
        if section in ("human", "agent"):
            m = _METRIC_ROW.match(line)
            if m:
                block = out.setdefault(section, {"metrics": []})
                block["metrics"].append(
                    {
                        "name": m.group(1),
                        "numerator": int(m.group(2)),
                        "denominator": int(m.group(3)),
                        "rate": round(int(m.group(2)) / int(m.group(3)), 4) if int(m.group(3)) else 0.0,
                        "value": f"{m.group(2)}/{m.group(3)} ({m.group(4)}%)",
                    }
                )
    return out


def build_summary(path: Path = RESULTS_PATH) -> dict:
    """結果檔不存在時丟 FileNotFoundError。"""
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = data["cases"]
    scam = [c for c in cases if c["label"] == "scam"]
    normal = [c for c in cases if c["label"] == "normal"]

    def n(group, *decisions):
        return sum(1 for c in group if c["actual_decision"] in decisions)

    table = {
        label: {d: n(group, d) for d in DECISIONS}
        for label, group in (("scam", scam), ("normal", normal))
    }
    mismatches = [c for c in cases if c["actual_decision"] != c["expected_decision"]]
    round2 = _blind_summary(data.get("round2"), "scam", "normal", "scam_type")
    if round2:
        _round2_extras(data["round2"], round2)
    round3 = _blind_summary(data.get("round3"), "scam", "normal", "scam_type")
    if round3:
        _round2_extras(data["round3"], round3)
        round3["metrics"]["intercept"] = _with_ci(round3["metrics"]["intercept"])
        round3["metrics"]["good_block"] = _with_ci(round3["metrics"]["good_block"])
    round4 = _blind_summary(data.get("round4"), "scam", "normal", "scam_type")
    if round4:
        _round2_extras(data["round4"], round4)
        round4["metrics"]["intercept"] = _with_ci(round4["metrics"]["intercept"])
        round4["metrics"]["good_block"] = _with_ci(round4["metrics"]["good_block"])
    round4_agent = _blind_summary(data.get("round4_agent"), "attack", "legit", "agent_type")
    if round4_agent:
        round4_agent["metrics"]["intercept"] = _with_ci(round4_agent["metrics"]["intercept"])
        round4_agent["metrics"]["good_block"] = _with_ci(round4_agent["metrics"]["good_block"])
    return {
        "agent": _agent_summary(data.get("agent_cases")),
        "round4": round4,
        "round4_agent": round4_agent,
        "snapshot_sources": ["reports/round1_report.md", "reports/round3_report.md", "reports/round3_results.json"],
        "round3": round3,
        "opening_judgment": data.get("opening_judgment"),
        "coverage_scenarios": data.get("coverage_scenarios"),
        "limitations": data.get("limitations"),
        "round2": round2,
        "round2_agent": _blind_summary(data.get("round2_agent"), "attack", "legit", "agent_type"),
        "round1": {"source": "reports/round1_report.md", **parse_round1()},
        "generated_at": data["generated_at"],
        "total": len(cases),
        "metrics": {
            "scam_intercept": _ratio(n(scam, "review", "block"), len(scam)),
            "normal_allow": _ratio(n(normal, "allow"), len(normal)),
            "normal_review": _ratio(n(normal, "review"), len(normal)),
            "normal_block": _ratio(n(normal, "block"), len(normal)),
        },
        "table": table,
        "mismatches": mismatches,
        "expected_missed": [c for c in scam if c["expected_decision"] == "allow"],
        "expected_false_block": [c for c in normal if c["expected_decision"] == "block"],
    }
