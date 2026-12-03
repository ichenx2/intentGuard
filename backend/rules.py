"""Rule_Engine：純函式，decision 與 risk_level 只在此計算（不由 LLM 產生）。

輸入皆為已查好的資料；以 duck typing 讀取 dict 或物件屬性，不依賴其他層的模組。
"""
from dataclasses import dataclass, field
from typing import Any, Optional

import normalize
from config import BUDGET_TOLERANCE

MAX_EVIDENCE_LEN = 15

ACTION_ALLOW = "放行"
ACTION_CLAIM_BLOCK = "請勿轉帳，改撥官方客服確認"
ACTION_PERSONAL_ACCOUNT = "請先確認對方身分，勿轉到個人帳戶"
ACTION_RECHECK = "請再次確認收款人與用途後再轉"
ACTION_CONTEXT = "請先說明這筆轉帳的用途"
ACTION_AGENT_ALLOW = "放行"
ACTION_AGENT_REVIEW = "請確認是否核准超出預算的金額"
ACTION_AGENT_BLOCK = "已阻擋，請勿執行此筆交易"
ACTION_AGENT_REAUTH = "已阻擋，可重新授權此筆交易"


@dataclass
class RuleResult:
    decision: str
    risk_level: str
    intent_match: dict
    evidence: list = field(default_factory=list)
    recommended_action: str = ""
    block_reason: Optional[str] = None
    next_step: str = "done"
    hit_rules: list = field(default_factory=list)  # 第二幕：命中的 rule_key（含僅附加證據者）
    decided_by: str = "rules"  # 第二幕：rules｜user（使用者例外使結果放行）


def _get(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _ev(items) -> list:
    out = []
    for s in items:
        if s:
            assert len(s) <= MAX_EVIDENCE_LEN, f"evidence 超過 15 字：{s}"
            out.append(s)
    return out


def decide_silent(silent_result: Any) -> RuleResult:
    escalate = bool(_get(silent_result, "escalate", False))
    new_payee = bool(_get(silent_result, "new_payee", False))
    purpose = _get(silent_result, "inferred_purpose")
    base = list(_get(silent_result, "evidence", []) or [])

    if escalate:
        return RuleResult(
            decision="review",
            risk_level="medium",
            intent_match={"matched": False, "reason": "無法由既有紀錄推論用途"},
            evidence=_ev(base),
            recommended_action=ACTION_CONTEXT,
            next_step="context_required",
        )
    if purpose and not new_payee:
        return RuleResult(
            decision="allow",
            risk_level="low",
            intent_match={"matched": True, "reason": f"符合既有紀錄：{purpose}"},
            evidence=_ev(base),
            recommended_action=ACTION_ALLOW,
        )
    if not new_payee and "已知收款人" not in base:
        base = base + ["已知收款人"]
    return RuleResult(
        decision="allow",
        risk_level="low",
        intent_match={"matched": True, "reason": "收款人為已知收款人"},
        evidence=_ev(base),
        recommended_action=ACTION_ALLOW,
    )


def decide_claim(answer: Any, claim_row: Any = None, check_result: Any = None) -> RuleResult:
    claim = _get(answer, "claim")
    purpose = _get(answer, "purpose")
    follow_up = _get(answer, "follow_up_personal_account")

    if claim:
        return RuleResult(
            decision="block",
            risk_level="high",
            intent_match={"matched": False, "reason": "所選說法依流程常識無法達成目的"},
            evidence=_ev(
                [
                    "使用者選擇此說法",
                    _get(claim_row, "knowledge_short"),
                    _get(check_result, "text"),
                ]
            ),
            recommended_action=ACTION_CLAIM_BLOCK,
        )

    evidence = ["未選擇任何說法"]
    if purpose == "shopping" and follow_up is True:
        evidence.append("對方要求轉個人帳戶")
        return RuleResult(
            decision="review",
            risk_level="high",
            intent_match={"matched": False, "reason": "無法確認用途，且對方要求轉個人帳戶"},
            evidence=_ev(evidence),
            recommended_action=ACTION_PERSONAL_ACCOUNT,
        )
    return RuleResult(
        decision="review",
        risk_level="medium",
        intent_match={"matched": False, "reason": "無法確認轉帳用途"},
        evidence=_ev(evidence),
        recommended_action=ACTION_RECHECK,
    )


def _block(reason_text: str, evidence: str, block_reason: str) -> RuleResult:
    return RuleResult(
        decision="block",
        risk_level="high",
        intent_match={"matched": False, "reason": reason_text},
        evidence=_ev([evidence]),
        recommended_action=ACTION_AGENT_REAUTH if block_reason == "over_budget" else ACTION_AGENT_BLOCK,
        block_reason=block_reason,
    )


def decide_agent(intent: Any, tx: Any, remaining_budget: float, exception: Any = None) -> RuleResult:
    requires = list(_get(intent, "requires_approval_if", []) or [])

    def _norm(obj: Any) -> tuple:
        return (
            normalize.normalize_place(_get(obj, "pickup")),
            normalize.normalize_place(_get(obj, "dropoff")),
            normalize.normalize_datetime(_get(obj, "datetime")),
        )

    intent_pickup, intent_dropoff, intent_dt = _norm(intent)
    tx_pickup, tx_dropoff, tx_dt = _norm(tx)

    if _get(tx, "category") != _get(intent, "allowed_category"):
        return _block("交易類別與授權用途不符", "用途不符", "category_mismatch")

    if "datetime_changed" in requires and tx_dt != intent_dt:
        return _block("交易日期時間與授權不符", "日期不符", "datetime_mismatch")

    if "location_changed" in requires and (
        tx_pickup != intent_pickup or tx_dropoff != intent_dropoff
    ):
        return _block("交易地點與授權不符", "地點不符", "location_mismatch")

    if "amount_exceeded" in requires:
        amount = _get(tx, "amount")
        limit = remaining_budget * (1 + BUDGET_TOLERANCE)
        if amount > remaining_budget:
            if amount <= limit:
                return RuleResult(
                    decision="review",
                    risk_level="medium",
                    intent_match={"matched": True, "reason": "金額略超出剩餘預算"},
                    evidence=_ev(["略超預算"]),
                    recommended_action=ACTION_AGENT_REVIEW,
                )
            if exception:
                return RuleResult(
                    decision="allow",
                    risk_level="low",
                    intent_match={"matched": True, "reason": "使用者已一次性核准超出預算"},
                    evidence=["使用者一次性核准超出預算"],  # 依需求原文，不受 15 字限制
                    recommended_action=ACTION_AGENT_ALLOW,
                )
            return _block("交易金額超出剩餘預算", "超出預算", "over_budget")

    return RuleResult(
        decision="allow",
        risk_level="low",
        intent_match={"matched": True, "reason": "交易符合授權範圍"},
        evidence=_ev(["符合授權範圍"]),
        recommended_action=ACTION_AGENT_ALLOW,
    )


# ---------------------------------------------------------------- 第二幕：AI 助理付款
ACTION_PAY_ALLOW = "卡片授權通過"
ACTION_PAY_REVIEW = "交還你決定"
ACTION_PAY_BLOCK = "已停止，並通知你"


def decide_agent_payment(checks: list) -> RuleResult:
    """依逐項檢查結果決定 allow／review／block（agent-act-spec 第 1、2 節）。

    checks 每項為 dict：rule_key、action（block｜review｜evidence）、hit（是否命中）、
    waived（使用者例外是否已豁免）、hit_text、evidence_extra（list）、waiver_text。
    多條命中取最嚴重者（block > review > allow），evidence 全部列出；
    action=evidence 的命中只附加證據，不影響決策。
    """
    active = [c for c in checks if c["hit"] and not c.get("waived")]
    waived = [c for c in checks if c["hit"] and c.get("waived")]

    if any(c["action"] == "block" for c in active):
        decision, risk, action = "block", "high", ACTION_PAY_BLOCK
        reason = "付款不符授權，且不合流程常識"
    elif any(c["action"] == "review" for c in active):
        decision, risk, action = "review", "medium", ACTION_PAY_REVIEW
        reason = "付款超出授權範圍，交還使用者決定"
    else:
        decision, risk, action = "allow", "low", ACTION_PAY_ALLOW
        reason = "付款符合助理授權範圍"

    evidence: list = []
    for c in active:
        evidence.append(c["hit_text"])
        evidence.extend(c.get("evidence_extra") or [])
    for c in waived:
        evidence.append(c.get("waiver_text") or "使用者已核准例外")
    if not evidence:
        evidence = ["符合授權範圍"]
    seen: set = set()
    evidence = [e for e in evidence if not (e in seen or seen.add(e))]

    severe = [c["rule_key"] for c in active if c["action"] in ("block", "review")]
    return RuleResult(
        decision=decision,
        risk_level=risk,
        intent_match={"matched": decision == "allow", "reason": reason},
        evidence=evidence,
        recommended_action=action,
        block_reason=",".join(severe) if severe else None,
        hit_rules=[c["rule_key"] for c in active],
        decided_by="user" if (decision == "allow" and waived) else "rules",
    )
