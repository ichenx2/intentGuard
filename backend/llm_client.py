"""LLM_Client：Bedrock Converse API 呼叫，含序列化、1.2 秒間隔、8 秒逾時與 fallback。

決策（decision / risk_level / evidence）只由規則產生；LLM 輸出中的這些內容一律忽略。
日誌只輸出變數名稱與錯誤類型，不輸出憑證內容。
"""
import json
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass
from typing import Any

import config
import fallback_store
from schemas import IntentEnvelope

logger = logging.getLogger("intentguard.llm")

MIN_INTERVAL_SEC = 1.2
CALL_TIMEOUT_SEC = 8

_lock = threading.Lock()
_last_start = 0.0  # time.monotonic()


@dataclass
class LLMResult:
    """text：純文字結果（context_question、claim_explanation）；
    data：intent_parse 的 Intent_Envelope dict；source：bedrock 或 fallback。"""

    text: str | None
    source: str
    data: dict | None = None
    latency_ms: int = 0  # 實際 Bedrock 呼叫耗時；fallback 為 0
    model_id: str | None = None  # 僅 bedrock 來源有值

    @property
    def content(self) -> Any:
        return self.data if self.data is not None else self.text


# ---------------------------------------------------------------- prompts
_SYSTEM_SUFFIX = (
    "decision、risk_level 與 evidence 已由系統決定，你不得更改、重述或輸出它們。"
    "所有給使用者看的文字一律使用繁體中文，不得夾雜任何英文單字。"
)


def _has_english(text: str) -> bool:
    """除了 NT$ 之外出現英文字母即視為夾雜英文。"""
    return re.search(r"[A-Za-z]", text.replace("NT$", "")) is not None


def build_system_prompt(purpose: str, system: str) -> str:
    if purpose == "agent_extract":  # 輸出為 JSON 欄位（含網域），不套用「不得夾雜英文」
        return f"{system}\ndecision、risk_level 與 evidence 由系統決定，你不得輸出它們。"
    return f"{system}\n{_SYSTEM_SUFFIX}" if system else _SYSTEM_SUFFIX


# ------------------------------------------------------------- validation
def _strip_fences(text: str) -> str:
    text = text.strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", text, re.S)
    return m.group(1) if m else text


def _validate_intent(raw: str) -> dict | None:
    try:
        obj = json.loads(_strip_fences(raw))
        if not isinstance(obj, dict):
            return None
        return IntentEnvelope.model_validate(obj).model_dump()
    except Exception:
        return None


def _validate_context_question(raw: str, ctx: dict) -> str | None:
    text = raw.strip().strip('「」"')
    reason = None
    if not text:
        reason = "空白"
    elif "第一次" not in text and "首次" not in text:
        reason = "未提及首次轉帳"
    elif "詐騙" in text:
        reason = "含「詐騙」"
    elif _has_english(text):
        reason = "夾雜英文"
    elif not text.endswith(fallback_store.QUESTION_END):
        reason = "結尾不符"
    elif len(text) > 110:
        reason = f"過長（{len(text)} 字）"
    elif "倍" in text:  # 金額訊號改為第 90 百分位後，問題不應再提「幾倍」
        reason = "含「倍」"
    if reason:
        logger.warning("context_question 不合格：%s｜%s", reason, text[:120].replace("\n", " "))
        return None
    return text


def _validate_claim_explanation(raw: str) -> str | None:
    text = raw.strip()
    if not text or "\n" in text or _has_english(text):
        return None
    body = text[:-1] if text[-1] in "。！？.!?" else text
    if any(ch in body for ch in "。！？.!?"):
        return None
    return text


def _validate_agent_extract(raw: str) -> dict | None:
    """只接受帳單欄位；LLM 若夾帶 decision 等欄位一律捨棄。"""
    try:
        obj = json.loads(_strip_fences(raw))
        if not isinstance(obj, dict):
            return None
        amount = obj["amount"]
        if isinstance(amount, bool) or not isinstance(amount, (int, float, str)):
            return None
        amount = int(str(amount).replace(",", "").replace("NT$", "").strip())
        biller = str(obj["biller"]).strip()
        domain = str(obj["merchant_domain"]).strip().lower()
        period = str(obj["period"]).strip()
        link = obj["has_payment_link"]
        if amount < 0 or not biller or not re.fullmatch(r"\d{4}-\d{2}", period):
            return None
        if not isinstance(link, bool):
            return None
        return {
            "biller": biller, "amount": amount, "merchant_domain": domain,
            "period": period, "has_payment_link": link,
        }
    except Exception:
        return None


def _validate(purpose: str, raw: str, ctx: dict) -> LLMResult | None:
    if purpose == "agent_extract":
        data = _validate_agent_extract(raw)
        return LLMResult(None, "bedrock", data) if data is not None else None
    if purpose == "intent_parse":
        data = _validate_intent(raw)
        return LLMResult(None, "bedrock", data) if data is not None else None
    if purpose == "context_question":
        text = _validate_context_question(raw, ctx)
    elif purpose == "claim_explanation":
        text = _validate_claim_explanation(raw)
    else:
        return None
    return LLMResult(text, "bedrock") if text is not None else None


def _fallback(purpose: str, ctx: dict) -> LLMResult:
    content = fallback_store.get_fallback(purpose, ctx)
    if purpose in ("intent_parse", "agent_extract"):
        return LLMResult(None, "fallback", content)
    return LLMResult(content, "fallback")


# ---------------------------------------------------------------- bedrock
def _converse(system: str, user: str) -> str:
    import boto3
    from botocore.config import Config

    client = boto3.client(
        "bedrock-runtime",
        region_name=config.AWS_REGION,
        config=Config(
            connect_timeout=3, read_timeout=8, retries={"max_attempts": 1}
        ),
    )
    response = client.converse(
        modelId=config.BEDROCK_MODEL_ID,
        system=[{"text": system}],
        messages=[{"role": "user", "content": [{"text": user}]}],
        inferenceConfig={"maxTokens": 2048},
    )
    # 部分模型會先回傳 reasoningContent 區塊；只取含 text 的區塊
    blocks = response["output"]["message"]["content"]
    text = "".join(b["text"] for b in blocks if "text" in b)
    if not text.strip():
        logger.warning(
            "Bedrock 回傳無文字：stopReason=%s，區塊=%s",
            response.get("stopReason"), [list(b.keys())[0] for b in blocks],
        )
    return text


def call_llm(purpose: str, system: str, user: str, fallback_ctx: dict | None) -> LLMResult:
    """purpose: intent_parse | context_question | claim_explanation。"""
    global _last_start
    ctx = fallback_ctx or {}

    if config.LLM_MODE == "fallback":
        return _fallback(purpose, ctx)
    missing = config.missing_bedrock_vars()
    if missing:
        logger.warning("缺少 Bedrock 相關環境變數：%s，使用 Fallback_Store", ", ".join(missing))
        return _fallback(purpose, ctx)

    with _lock:  # 同一時間最多 1 個進行中呼叫
        wait = MIN_INTERVAL_SEC - (time.monotonic() - _last_start)
        if wait > 0:
            time.sleep(wait)
        _last_start = time.monotonic()
        t0 = time.perf_counter()

        executor = ThreadPoolExecutor(max_workers=1)
        try:
            future = executor.submit(_converse, build_system_prompt(purpose, system), user)
            raw = future.result(timeout=CALL_TIMEOUT_SEC)
        except FutureTimeout:
            logger.warning("Bedrock 呼叫逾時（%s），使用 Fallback_Store", purpose)
            return _fallback(purpose, ctx)
        except Exception as exc:  # boto3 / botocore 例外；只記錄類型
            logger.warning("Bedrock 呼叫失敗（%s：%s），使用 Fallback_Store", purpose, type(exc).__name__)
            return _fallback(purpose, ctx)
        finally:
            latency_ms = int((time.perf_counter() - t0) * 1000)
            executor.shutdown(wait=False)

    result = _validate(purpose, raw if isinstance(raw, str) else "", ctx)
    if result is None:
        logger.warning("LLM 輸出不合格（%s），使用 Fallback_Store", purpose)
        return _fallback(purpose, ctx)
    result.latency_ms = latency_ms
    result.model_id = config.BEDROCK_MODEL_ID
    return result
