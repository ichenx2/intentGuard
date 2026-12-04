"""環境設定：讀取 Env_File（.env）與常數。

注意：日誌只輸出缺少的變數「名稱」，絕不輸出憑證內容。
"""
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

logger = logging.getLogger("intentguard.config")

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent

# 不覆寫已存在的環境變數（例如 evaluate.py 先設定的 LLM_MODE=fallback）
load_dotenv(PROJECT_ROOT / ".env", override=False)

# 固定常數
AWS_REGION = "us-west-2"
AMOUNT_PERCENTILE = 90  # 第一層金額訊號：本筆 > 近 3 個月單筆金額的第 90 百分位
AMOUNT_MIN_HISTORY = 5  # 紀錄少於此筆數時改用 AMOUNT_FALLBACK
AMOUNT_FALLBACK = 10000
BUDGET_TOLERANCE = 0.05

BEDROCK_REQUIRED_VARS = (
    "BEDROCK_MODEL_ID",
    "AWS_ACCESS_KEY_ID",
    "AWS_SECRET_ACCESS_KEY",
    "AWS_SESSION_TOKEN",
)


def _get(name: str, default: str = "") -> str:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


DEMO_TODAY = _get("DEMO_TODAY", "2026-12-05")
LLM_MODE = _get("LLM_MODE", "bedrock").lower()
BEDROCK_MODEL_ID = _get("BEDROCK_MODEL_ID")


def _resolve_db_path(raw: str) -> str:
    p = Path(raw)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    return str(p)


DB_PATH = _resolve_db_path(_get("DB_PATH", "backend/intentguard.db"))


def missing_bedrock_vars() -> list[str]:
    """回傳缺少的 Bedrock 相關變數名稱（不含任何值）。"""
    return [name for name in BEDROCK_REQUIRED_VARS if not _get(name)]


def bedrock_available() -> bool:
    return LLM_MODE != "fallback" and not missing_bedrock_vars()


def log_missing_bedrock_vars() -> list[str]:
    """若 LLM_MODE 不是 fallback 且有變數缺少，只記錄變數名稱。"""
    if LLM_MODE == "fallback":
        return []
    missing = missing_bedrock_vars()
    if missing:
        logger.warning(
            "缺少 Bedrock 相關環境變數：%s，將改用 Fallback_Store",
            ", ".join(missing),
        )
    return missing


log_missing_bedrock_vars()
