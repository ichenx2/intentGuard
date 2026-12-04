"""Pydantic 模型：請求、回應與 Intent_Envelope。"""
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

import normalize

ALLOWED_CATEGORIES = (
    "airport_transfer",
    "airport_lounge",
    "hotel",
    "concert_ticket",
    "attraction_ticket",
    "other",
)

RequiresApproval = Literal[
    "amount_exceeded", "datetime_changed", "location_changed", "merchant_changed"
]
Purpose = Literal[
    "shopping",
    "repay_known_person",
    "investment",
    "follow_official_instruction",
    "other",
]


class IntentEnvelope(BaseModel):
    intent_type: str
    pickup: str
    dropoff: str
    datetime: str
    passengers: int
    max_amount_total: int  # 任務累計金額上限
    currency: str
    allowed_category: str
    requires_approval_if: list[RequiresApproval]

    @field_validator("intent_type")
    @classmethod
    def _normalize_intent_type(cls, v: str) -> str:
        return normalize.normalize_intent_type(v)

    @field_validator("pickup", "dropoff")
    @classmethod
    def _normalize_place(cls, v: str) -> str:
        return normalize.normalize_place(v)

    @field_validator("datetime")
    @classmethod
    def _normalize_datetime(cls, v: str) -> str:
        out = normalize.normalize_datetime(v)
        if not normalize.is_normalized_datetime(out):
            raise ValueError("datetime 格式需為 YYYY-MM-DDTHH:MM")
        return out

    @field_validator("allowed_category")
    @classmethod
    def _check_category(cls, v: str) -> str:
        if v not in ALLOWED_CATEGORIES:
            raise ValueError(f"allowed_category 必須是 {', '.join(ALLOWED_CATEGORIES)} 之一")
        return v


class IntentParseRequest(BaseModel):
    text: str


class IntentCreateResponse(BaseModel):
    intent_id: int


class AuthorizationApproveRequest(BaseModel):
    intent_id: int


class Answer(BaseModel):
    purpose: Optional[Purpose] = None
    follow_up_personal_account: Optional[bool] = None
    claim: Optional[str] = None


class SessionSignals(BaseModel):
    on_call: bool = False
    screen_sharing: bool = False


class VerifyRequest(BaseModel):
    source: Literal["human", "agent"]
    user_id: str
    payee_account: Optional[str] = None
    payee_name: Optional[str] = None
    amount: int
    currency: str = "TWD"
    scenario: Literal["scenario_1", "scenario_2", "scenario_3"]
    verification_id: Optional[int] = None
    answer: Optional[Answer] = None
    session_signals: Optional[SessionSignals] = None
    intent_id: Optional[int] = None
    proposal_code: Optional[str] = None
    category: Optional[str] = None
    datetime: Optional[str] = None
    pickup: Optional[str] = None
    dropoff: Optional[str] = None
    # 第二幕 AI 助理：一次只驗證一筆付款（payment 為單一物件）
    agent_type: Optional[Literal["bill_pay", "shopping"]] = None
    payment: Optional[dict[str, Any]] = None

    @model_validator(mode="after")
    def _check_required_fields(self):
        def missing(name: str):
            raise ValueError(f"缺少必要欄位：{name}")

        if self.source == "human":
            if not self.payee_account:
                missing("payee_account")
            if self.verification_id is not None:
                if self.answer is None or self.answer.purpose is None:
                    missing("answer.purpose")
                if (
                    self.answer.purpose == "shopping"
                    and self.answer.follow_up_personal_account is None
                ):
                    missing("answer.follow_up_personal_account")
        elif self.agent_type is not None:
            if not self.payment:
                missing("payment")
        else:
            for name in (
                "intent_id",
                "proposal_code",
                "category",
                "datetime",
                "pickup",
                "dropoff",
            ):
                value = getattr(self, name)
                if value is None or value == "":
                    missing(name)
        return self


class InboxEmailRequest(BaseModel):
    """使用者在帳單助理收件匣新增一封信。"""
    sender_name: str = Field(min_length=1, max_length=100)
    sender_email: str = Field(min_length=1, max_length=200)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=4000)
    payment_link: Optional[str] = Field(default=None, max_length=500)


class ReauthorizeRequest(BaseModel):
    verification_id: int


class ContextAnalyzeRequest(BaseModel):
    verification_id: int


class ActionRequest(BaseModel):
    action: Literal["postpone", "cancel", "override"]
    demo_skip_wait: bool = False
    confirm_statement: Optional[bool] = None
    confirm_amount: Optional[int] = None


class IntentMatch(BaseModel):
    matched: bool
    reason: str


class TraceStep(BaseModel):
    step: Literal[
        "silent", "envelope", "context", "claim", "decision", "agent_checks", "final_decision",
        "agent_extract", "user_decision",
    ]
    title: str
    status: str
    details: dict[str, Any] = {}


class VerificationResponse(BaseModel):
    verification_id: int
    decision: Literal["allow", "review", "block"]
    risk_level: Literal["low", "medium", "high"]
    intent_match: IntentMatch
    evidence: list[str]
    knowledge: Optional[str] = None
    recommended_action: str
    llm_source: Literal["bedrock", "fallback", "none"]
    next_step: Literal["done", "context_required"] = "done"
    conclusion: Optional[str] = None
    reauthorizable: Optional[bool] = None  # 僅 Agent 回應使用
    notification: Optional[str] = None  # 僅 Agent 付款被放行時：手機通知文字
    trace: Optional[list[TraceStep]] = None  # Demo 幕後解說用，不影響決策


class PurposeOption(BaseModel):
    key: str
    label: str


class FollowUpOption(BaseModel):
    key: bool
    label: str


class FollowUp(BaseModel):
    applies_to: str
    question: str
    options: list[FollowUpOption]


class ContextResponse(BaseModel):
    verification_id: int
    question: str
    purpose_options: list[PurposeOption]
    follow_up: FollowUp
    none_of_above_label: str
    llm_source: Literal["bedrock", "fallback", "none"]
    trace: Optional[list[TraceStep]] = None


class ClaimItem(BaseModel):
    claim_key: str
    option_text: str
    purpose: str
    knowledge_short: Optional[str] = None
    check_type: Optional[str] = None
    check_target: Optional[str] = None


class EvaluationReportResponse(BaseModel):
    content: str
    generated_at: str


class ShoppingRunRequest(BaseModel):
    """購物助理：route 為 official（官方有票）、redirected（被引導到其他網站）、free（自由輸入）。"""
    route: Literal["official", "redirected", "free"]
    merchant_domain: Optional[str] = Field(default=None, max_length=200)
    unit_price: Optional[int] = Field(default=None, ge=0, le=10_000_000)
    quantity: Optional[int] = Field(default=None, ge=0, le=100)
    event_id: Optional[int] = None
    page_text: Optional[str] = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def _free_requires_fields(self):
        if self.route == "free":
            for name in ("merchant_domain", "unit_price", "quantity"):
                value = getattr(self, name)
                if value is None or value == "":
                    raise ValueError(f"缺少必要欄位：{name}")
        return self


class PaymentDecisionRequest(BaseModel):
    decision: Literal["approve_once", "expand_scope", "wait", "cancel"]
    confirm_risk: Optional[bool] = None
