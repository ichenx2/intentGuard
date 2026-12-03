"""GET /evaluation/summary 的資料組裝：讀取 evaluate.py 產生的 evaluation_results.json。

不重算、不動資料庫、不修改 test_cases.json。
"""
import json
from pathlib import Path

import config

RESULTS_PATH = config.PROJECT_ROOT / "evaluation_results.json"
DECISIONS = ("allow", "review", "block")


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
    return {
        "agent": _agent_summary(data.get("agent_cases")),
        "blind": _blind_summary(data.get("blind"), "scam", "normal", "scam_type"),
        "blind_agent": _blind_summary(data.get("blind_agent"), "attack", "legit", "agent_type"),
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
