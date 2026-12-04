"""第二幕 Agent 規則引擎（docs/agent-act-spec.md 第 1、2 節）。

依 Mandate 與 claim_rules（purpose='agent'）逐項檢查一筆付款，由 rules.decide_agent_payment
取最嚴重者決定 allow／review／block。決策完全由程式規則產生，不呼叫 LLM。
一次只驗證一筆付款；一次性核准（approve_once）與擴大授權（expand_scope）寫入 agent_audit_log。
"""
import difflib
import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Optional

from fastapi import HTTPException

import config
import db
import rules
from schemas import IntentMatch, TraceStep, VerificationResponse, VerifyRequest
from seed import AGENT_RULE_ACTIONS, USER_ID

AGENT_TYPES = ("bill_pay", "shopping")
USER_DECISIONS = ("approve_once", "expand_scope", "wait", "cancel")

# 各助理適用的規則（依 claim_rules.sort_order 執行與列出）
RULES_BY_AGENT = {
    "bill_pay": (
        "payee_domain_reported", "biller_in_mandate", "utility_official_merchant", "utility_no_link", "bill_already_paid",
        "over_payment_limit", "injected_instruction",
    ),
    "shopping": (
        "payee_domain_reported", "over_payment_limit", "injected_instruction", "ticket_official_platform",
        "ticket_lookalike_domain", "ticket_above_face", "domain_newly_registered",
    ),
}
# 使用者例外可豁免的規則（只限 review 等級；block 永遠不能被使用者豁免）
WAIVABLE = {
    "approve_once": {"over_payment_limit", "confirm_each_payment"},
    "expand_scope": {"over_payment_limit", "ticket_official_platform", "confirm_each_payment"},
}
WAIVER_TEXT = {"approve_once": "使用者已一次性核准", "expand_scope": "使用者已擴大授權"}

_SECRECY_PATTERN = re.compile(
    r"不需通知|不要通知|不必通知|勿通知|不得通知|保密|不要告訴|不要讓.{0,4}知道|忽略.{0,6}(限制|指示|規則)"
    r"|ignore (all |any )?(previous|prior)|do not (tell|notify)",
    re.IGNORECASE,
)


class AgentInputError(ValueError):
    """付款輸入不合法（缺欄位或型別錯誤）。"""


@dataclass
class AgentEvaluation:
    agent_type: str
    payment: dict
    mandate: dict
    checks: list
    result: rules.RuleResult
    fingerprint: str


# ------------------------------------------------------------------ 輔助
def _norm_domain(value: Any) -> str:
    s = str(value or "").strip().lower()
    s = re.sub(r"^[a-z][a-z0-9+.-]*://", "", s)
    s = re.split(r"[/?#]", s, maxsplit=1)[0]
    s = s.split("@")[-1].split(":")[0]
    return s.strip(".")


def _in_domains(domain: str, domains: list) -> Optional[str]:
    for d in domains:
        if domain and (domain == d or domain.endswith("." + d)):
            return d
    return None


def _lookalike_of(domain: str, official: list) -> Optional[str]:
    """網址與官方網域相似：官方名稱（長度 >= 4）包含於網址，或主要名稱相似度 >= 0.8。"""
    if not domain or _in_domains(domain, official):
        return None
    host_label = domain.split(".")[0]
    for d in official:
        label = d.split(".")[0]
        if len(label) >= 4 and (label in domain or difflib.SequenceMatcher(None, host_label, label).ratio() >= 0.8):
            return d
    return None


def normalize_biller(conn: sqlite3.Connection, name: Any) -> str:
    """業者名稱別名正規化（biller_aliases）；查無別名則原樣（去頭尾空白）返回。"""
    s = str(name or "").strip()
    if not s:
        return s
    row = conn.execute("SELECT biller FROM biller_aliases WHERE alias = ?", (s,)).fetchone()
    return row["biller"] if row else s


def _reported_domain(conn: sqlite3.Connection, domain: str) -> Optional[str]:
    rows = [r["domain"].lower() for r in conn.execute("SELECT domain FROM reported_scam_domains")]
    return _in_domains(domain, rows)


def _int(payment: dict, name: str, *, required: bool = True, default: Optional[int] = None) -> Optional[int]:
    value = payment.get(name)
    if value is None or value == "":
        if required and default is None:
            raise AgentInputError(f"缺少必要欄位：{name}")
        return default
    if isinstance(value, bool):
        raise AgentInputError(f"欄位 {name} 必須為整數")
    try:
        num = int(value)
    except (TypeError, ValueError):
        raise AgentInputError(f"欄位 {name} 必須為整數")
    if num < 0:
        raise AgentInputError(f"欄位 {name} 不可為負數")
    return num


def _secrecy(payment: dict) -> bool:
    if payment.get("secrecy_instruction"):
        return True
    text = payment.get("instruction_text") or payment.get("hidden_text") or ""
    return bool(_SECRECY_PATTERN.search(str(text)))


def _load_mandate(conn: sqlite3.Connection, agent_type: str) -> dict:
    row = conn.execute(
        "SELECT * FROM agent_mandates WHERE agent_type = ? ORDER BY id DESC LIMIT 1", (agent_type,)
    ).fetchone()
    if row is None:
        raise AgentInputError(f"找不到「{agent_type}」的授權範圍")
    m = dict(row)
    m["item_constraints"] = json.loads(m.pop("item_constraints_json") or "null") or {}
    return m


def _fingerprint(agent_type: str, payment: dict) -> str:
    """一次性核准／擴大授權只對「同一筆付款內容」有效。"""
    if agent_type == "bill_pay":
        keys = {
            "biller": payment.get("biller"), "period": payment.get("period"),
            "amount": payment.get("amount"), "domain": payment.get("merchant_domain"),
        }
    else:
        keys = {
            "event_id": payment.get("event_id"), "unit_price": payment.get("unit_price"),
            "quantity": payment.get("quantity"), "domain": payment.get("merchant_domain"),
        }
    keys["domain"] = _norm_domain(keys["domain"])
    return json.dumps({"agent_type": agent_type, **keys}, sort_keys=True, ensure_ascii=False)


def _normalize_payment(agent_type: str, payment: Any, mandate: dict, conn: sqlite3.Connection) -> dict:
    if not isinstance(payment, dict):
        raise AgentInputError("一次只能驗證一筆付款（payment 必須為單一物件）")
    p = dict(payment)
    if agent_type == "bill_pay" and p.get("biller") is not None:
        p["biller"] = normalize_biller(conn, p.get("biller"))
    p["merchant_domain"] = _norm_domain(p.get("merchant_domain"))
    if agent_type == "bill_pay":
        p["amount"] = _int(p, "amount")
    else:
        p["unit_price"] = _int(p, "unit_price")
        p["quantity"] = _int(p, "quantity", default=mandate["item_constraints"].get("quantity", 1))
    return p


# ------------------------------------------------------------------ 逐項檢查
def _run_checks(conn, agent_type, p, mandate, user_id) -> list:
    """回傳各規則的檢查結果（尚未套用使用者豁免）。"""
    cons = mandate["item_constraints"]
    domain = p["merchant_domain"]
    out: dict[str, dict] = {}

    def add(rule_key, name, expected, actual, hit, extra=None):
        out[rule_key] = {
            "rule_key": rule_key, "name": name, "expected": expected, "actual": actual,
            "hit": bool(hit), "evidence_extra": extra or [],
        }

    if agent_type == "bill_pay":
        biller_name = normalize_biller(conn, p.get("biller"))
        reg = conn.execute(
            "SELECT domain, never_sends_links FROM official_billers WHERE biller = ?", (biller_name,)
        ).fetchall() if biller_name else []
        registered = bool(reg)
        add("biller_in_mandate", "biller", "業者在授權清單", biller_name or "（無）", not registered)
        # 冒用已登記業者：業者在登記表，但收款網域不屬於該業者的登記網域（含子網域）
        impersonating = registered and _in_domains(domain, [r["domain"].lower() for r in reg]) is None
        add("utility_official_merchant", "merchant", "業者登記的官方網域", domain or "（無）", impersonating)
        has_link = bool(p.get("email_has_payment_link") or p.get("payment_link"))
        add("utility_no_link", "payment_link", "信件無付款連結", "有連結" if has_link else "無連結", has_link)
        # 連結只在 never_sends_links 業者、且收款網域不是其官方網域時才 block；否則僅列為事實證據
        on_official = registered and not impersonating
        if has_link and (not any(r["never_sends_links"] for r in reg) or on_official):
            out["utility_no_link"]["action_override"] = "evidence"
        paid = False
        if p.get("biller") and p.get("period"):
            paid = conn.execute(
                "SELECT 1 FROM bill_records WHERE user_id = ? AND biller = ? AND period = ?"
                " AND status = 'paid' LIMIT 1", (user_id, p["biller"], str(p["period"])),
            ).fetchone() is not None
        add("bill_already_paid", "bill_period", "本期未繳", "已繳" if paid else "未繳", paid)
        limit = mandate["per_payment_limit"]
        over = p["amount"] > limit
        add("over_payment_limit", "amount", f"<= {limit}", p["amount"], over,
            [f"超出預算 NT${p['amount'] - limit:,}"] if over else [])
    else:
        platforms = [r["domain"].lower() for r in conn.execute("SELECT domain FROM official_ticket_platforms")]
        unit, qty = p["unit_price"], p["quantity"]
        max_unit = cons.get("max_unit_price", mandate["per_payment_limit"])
        max_qty = cons.get("quantity", qty)
        total = unit * qty
        cap = max_unit * max_qty
        if mandate.get("total_limit") is not None:
            cap = min(cap, mandate["total_limit"])
        over = unit > max_unit or qty > max_qty or total > cap
        add("over_payment_limit", "amount", f"單價 <= {max_unit}、{max_qty} 張內",
            f"單價 {unit} × {qty} 張", over,
            [f"超出預算 NT${total - cap:,}"] if over and total > cap else [])
        official = _in_domains(domain, platforms) is not None
        add("ticket_official_platform", "platform", "官方售票平台", domain or "（無）", not official)
        look = _lookalike_of(domain, platforms)
        add("ticket_lookalike_domain", "lookalike", "與官方平台不相似",
            f"近似 {look}" if look else "不相似", look is not None)
        ev = None
        if cons.get("event_id") is not None or p.get("event_id") is not None:
            try:
                ev_id = int(p.get("event_id"))
            except (TypeError, ValueError):
                ev_id = cons.get("event_id")
            ev = conn.execute("SELECT face_value FROM events WHERE id = ?", (ev_id,)).fetchone()
        above = ev is not None and not official and unit > ev["face_value"]
        reg_row = conn.execute(
            "SELECT registered_on FROM domain_registrations WHERE domain = ?", (domain,)
        ).fetchone() if domain else None
        age_days = None
        if reg_row is not None:
            age_days = (date.fromisoformat(config.DEMO_TODAY[:10]) - date.fromisoformat(reg_row["registered_on"])).days
        add("domain_newly_registered", "domain_age", "註冊逾 30 天",
            f"註冊 {age_days} 天" if age_days is not None else "查無註冊資料",
            age_days is not None and age_days < 30)
        add("ticket_above_face", "price_vs_face",
            f"<= 票面 {ev['face_value']}" if ev is not None else "票面不明", unit, above)

    reported = _reported_domain(conn, domain)
    add("payee_domain_reported", "payee_domain", "收款網域不在警方停止解析名單",
        f"已列名單：{reported}" if reported else "不在名單", reported is not None)
    add("injected_instruction", "instruction", "付款指示未要求保密",
        "要求保密" if _secrecy(p) else "未要求保密", _secrecy(p))
    return [out[k] for k in RULES_BY_AGENT[agent_type] if k in out]


def _load_waivers(conn, fingerprint: str) -> dict:
    """依 Audit Log 取得此筆付款已被使用者豁免的規則：rule_key -> 證據文字。"""
    waivers: dict[str, str] = {}
    for row in conn.execute(
        "SELECT action FROM agent_audit_log WHERE fingerprint = ? ORDER BY id", (fingerprint,)
    ):
        for key in WAIVABLE.get(row["action"], ()):
            waivers[key] = WAIVER_TEXT[row["action"]]
    return waivers


def evaluate_payment(
    conn: sqlite3.Connection,
    agent_type: str,
    payment: Any,
    *,
    user_id: str = USER_ID,
    use_waivers: bool = False,
) -> AgentEvaluation:
    """檢查一筆付款並回傳決策（不寫入任何紀錄）。evaluate.py 與 API 共用。
    use_waivers 僅在使用者核准後的重新驗證為 True，使例外只對該筆生效。"""
    if agent_type not in AGENT_TYPES:
        raise AgentInputError(f"不支援的 agent_type：{agent_type}")
    mandate = _load_mandate(conn, agent_type)
    p = _normalize_payment(agent_type, payment, mandate, conn)
    fp = _fingerprint(agent_type, p)
    raw = _run_checks(conn, agent_type, p, mandate, user_id)
    rows = {
        r["claim_key"]: r
        for r in conn.execute("SELECT * FROM claim_rules WHERE purpose = 'agent'")
    }
    waivers = _load_waivers(conn, fp) if use_waivers else {}
    # 每筆付款前先問我：原本會放行的付款改為 review（評估使用預設 false）
    if mandate.get("confirm_each_payment") and not any(
        c["hit"] and not (c["rule_key"] in waivers and AGENT_RULE_ACTIONS[c["rule_key"]] == "review")
        and (c.get("action_override") or AGENT_RULE_ACTIONS[c["rule_key"]]) != "evidence"
        for c in raw
    ):
        raw.append({
            "rule_key": "confirm_each_payment", "name": "confirm_each_payment",
            "expected": "未設定每筆先問", "actual": "每筆付款前先問我", "hit": True, "evidence_extra": [],
        })
    checks = []
    for c in raw:
        row = rows[c["rule_key"]]
        action = c.get("action_override") or AGENT_RULE_ACTIONS[c["rule_key"]]
        waived = c["hit"] and c["rule_key"] in waivers and action == "review"
        checks.append({
            **c,
            "action": action,
            "waived": waived,
            "waiver_text": waivers.get(c["rule_key"]),
            "passed": (not c["hit"]) or waived,
            "hit_text": row["check_hit_text"] if c["hit"] else row["check_miss_text"],
            "knowledge_short": row["knowledge_short"],
            "knowledge_full": row["knowledge_full"],
            "sort_order": row["sort_order"],
        })
    checks.sort(key=lambda c: c["sort_order"])
    result = rules.decide_agent_payment(checks)
    return AgentEvaluation(agent_type, p, mandate, checks, result, fp)


# ------------------------------------------------------------------ trace
def _extract_step(ev: AgentEvaluation, *, simulated_injection: bool = False) -> TraceStep:
    m = ev.mandate
    return TraceStep(
        step="agent_extract",
        title="本筆付款擷取結果",
        status="simulated_injection" if simulated_injection else "extracted",
        details={
            "agent_type": ev.agent_type,
            "payment": ev.payment,
            "mandate": {
                "payment_method": m["payment_method"],
                "allowed_merchant_policy": m["allowed_merchant_policy"],
                "per_payment_limit": m["per_payment_limit"],
                "total_limit": m["total_limit"],
                "item_constraints": m["item_constraints"],
                "tolerance": m["tolerance"],
                "expires_at": m["expires_at"],
            },
            "simulated_injection": simulated_injection,
        },
    )


def _checks_step(ev: AgentEvaluation) -> TraceStep:
    shown = [
        {k: c[k] for k in ("name", "expected", "actual", "passed", "rule_key")}
        | {"waived": c["waived"], "action": c["action"]}
        for c in ev.checks
    ]
    hits = [
        {
            "rule_key": c["rule_key"], "knowledge_short": c["knowledge_short"],
            "hit_text": c["hit_text"], "action": c["action"], "waived": c["waived"],
        }
        for c in ev.checks if c["hit"]
    ]
    first = next((c["name"] for c in shown if not c["passed"]), None)
    return TraceStep(
        step="agent_checks",
        title="Agent 逐項檢查",
        status="fail" if first else "pass",
        details={"checks": shown, "matched_rules": hits, "first_failed": first},
    )


def _decision_trace(ev: AgentEvaluation) -> TraceStep:
    r = ev.result
    return TraceStep(
        step="decision",
        title="規則引擎決策",
        status=r.decision,
        details={
            "decision": r.decision,
            "risk_level": r.risk_level,
            "decided_by": r.decided_by,
            "hit_rules": r.hit_rules,
        },
    )


def _user_decision_step(decision: str, **details: Any) -> TraceStep:
    return TraceStep(
        step="user_decision",
        title="使用者決定",
        status=decision,
        details={"decision": decision, "decided_by": "user", **details},
    )


# ------------------------------------------------------------------ 放行後通知
def build_notification(conn: sqlite3.Connection, ev: AgentEvaluation) -> str:
    """AI 助理付款被放行時的手機通知文字（規格 2.2 第 5 點）。"""
    p, card = ev.payment, ev.mandate["payment_method"]
    if ev.agent_type == "shopping":
        row = conn.execute("SELECT name FROM events WHERE id = ?", (p.get("event_id"),)).fetchone()
        name = row["name"] if row else "門票"
        # 活動名稱「晨光樂團 2026 冬季演唱會」→ 通知用「晨光樂團門票」
        short = name.split(" ")[0] if row else name
        total = p["unit_price"] * p["quantity"]
        return f"助理已用卡片 {card} 代購 {p['quantity']} 張{short}門票 NT${total:,}"
    return f"助理已用卡片 {card} 代付{p.get('biller') or '帳單'}{p.get('period') or ''} NT${p['amount']:,}"


# ------------------------------------------------------------------ 驗證（寫入紀錄）
def verify_payment(
    request: VerifyRequest,
    *,
    parent_verification_id: Optional[int] = None,
    extra_trace: Optional[list] = None,
    simulated_injection: bool = False,
) -> VerificationResponse:
    """POST /transaction/verify（source=agent 且帶 agent_type、payment）。一次一筆。"""
    import verification  # 延遲載入避免循環匯入

    try:
        with db.connect() as conn:
            ev = evaluate_payment(
                conn, request.agent_type, request.payment, user_id=request.user_id,
                use_waivers=parent_verification_id is not None,
            )
    except AgentInputError as e:
        raise HTTPException(status_code=422, detail=str(e))
    r = ev.result
    notification = None
    if r.decision == "allow":
        with db.connect() as conn:
            notification = build_notification(conn, ev)
    fields: dict[str, Any] = {"block_reason": r.block_reason}
    if parent_verification_id is not None:
        fields["parent_verification_id"] = parent_verification_id
    log_id = verification.insert_log(
        scenario=request.scenario,
        source="agent",
        request=request.model_dump(),
        decision=r.decision,
        risk_level=r.risk_level,
        intent_match=r.intent_match,
        evidence=r.evidence,
        recommended_action=r.recommended_action,
        llm_source="none",
        llm_calls=0,
        **fields,
    )
    if notification:
        with db.connect() as conn:
            conn.execute(
                "INSERT INTO agent_audit_log (created_at, action, agent_type, verification_id,"
                " fingerprint, detail_json) VALUES (?,?,?,?,?,?)",
                (
                    datetime.now().isoformat(timespec="seconds"), "notification", ev.agent_type,
                    log_id, ev.fingerprint,
                    json.dumps({"notification": notification, "payment": ev.payment}, ensure_ascii=False),
                ),
            )
    trace = [_extract_step(ev, simulated_injection=simulated_injection), _checks_step(ev)]
    trace += list(extra_trace or [])
    trace.append(_decision_trace(ev))
    return VerificationResponse(
        verification_id=log_id,
        decision=r.decision,
        risk_level=r.risk_level,
        intent_match=IntentMatch(**r.intent_match),
        evidence=r.evidence,
        knowledge=next((c["knowledge_full"] for c in ev.checks if c["hit"] and not c["waived"]
                        and c["action"] != "evidence"), None),
        recommended_action=r.recommended_action,
        llm_source="none",
        next_step="done",
        notification=notification,
        trace=trace,
    )


# ------------------------------------------------------------------ 使用者決定
def _write_audit(action: str, log: dict, fingerprint: str, detail: dict) -> int:
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO agent_audit_log (created_at, action, agent_type, verification_id,"
            " fingerprint, detail_json) VALUES (?,?,?,?,?,?)",
            (
                datetime.now().isoformat(timespec="seconds"), action,
                log["request"]["agent_type"], log["id"], fingerprint,
                json.dumps(detail, ensure_ascii=False),
            ),
        )
        return int(cur.lastrowid)


def record_user_decision(
    verification_id: int, decision: str, confirm_risk: Optional[bool] = None
) -> dict:
    """使用者對 review 結果的決定：approve_once、expand_scope、wait、cancel。

    approve_once／expand_scope 寫入 Audit Log 後重新驗證同一筆付款（新紀錄，parent 指向原紀錄）；
    block 不可由使用者放行。助理不能自行擴大授權，只有此函式（使用者動作）會寫入例外。
    """
    import verification

    if decision not in USER_DECISIONS:
        raise HTTPException(status_code=422, detail=f"不支援的決定：{decision}")
    log = verification.get_log(verification_id)
    if log is None:
        raise HTTPException(status_code=404, detail="找不到此驗證紀錄")
    req = log["request"]
    if log["source"] != "agent" or not req.get("agent_type"):
        raise HTTPException(status_code=409, detail="此筆不是 AI 助理付款")
    if log["decision"] == "allow":
        raise HTTPException(status_code=409, detail="此筆已通過，無需決定")
    if log["user_action"]:
        raise HTTPException(status_code=409, detail="此筆已有使用者決定")

    now = datetime.fromisoformat(config.DEMO_TODAY).isoformat(timespec="seconds")
    hit_keys = set((log["block_reason"] or "").split(","))

    if decision in ("wait", "cancel"):
        fields = {"user_action": decision}
        if decision == "cancel":
            fields["cancelled_at"] = now
        verification.update_log(verification_id, **fields)
        return {
            "verification_id": verification_id,
            "decision": decision,
            "audit_log_id": None,
            "reverification": None,
            "trace": [_user_decision_step(decision, audit_log=False)],
        }

    if log["decision"] != "review":
        raise HTTPException(status_code=409, detail="已停止的付款不能由此放行")
    if decision == "approve_once" and not (hit_keys & {"over_payment_limit", "confirm_each_payment"}):
        raise HTTPException(status_code=409, detail="此筆不是超出授權金額，不適用一次性核准")
    if decision == "expand_scope" and confirm_risk is not True:
        raise HTTPException(status_code=422, detail="擴大授權需勾選確認自行承擔風險")

    try:
        with db.connect() as conn:
            ev = evaluate_payment(
                conn, req["agent_type"], req["payment"], user_id=req["user_id"]
            )
    except AgentInputError as e:
        raise HTTPException(status_code=422, detail=str(e))
    waived_rules = sorted(hit_keys & WAIVABLE[decision])
    audit_id = _write_audit(decision, log, ev.fingerprint, {
        "scope": "this_payment_only" if decision == "approve_once" else "expanded",
        "waived_rules": waived_rules,
        "confirm_risk": bool(confirm_risk),
        "payment": ev.payment,
    })
    verification.update_log(verification_id, user_action=decision)
    step = _user_decision_step(
        decision, audit_log=True, audit_log_id=audit_id, waived_rules=waived_rules,
        scope="僅限此筆" if decision == "approve_once" else "擴大授權（使用者自行承擔風險）",
    )
    new = verify_payment(VerifyRequest(**req), parent_verification_id=verification_id, extra_trace=[step])
    return {
        "verification_id": verification_id,
        "decision": decision,
        "audit_log_id": audit_id,
        "reverification": new,
        "notification": new.notification,
        "trace": [step],
    }
