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
