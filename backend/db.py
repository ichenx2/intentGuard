"""sqlite3 連線與 schema（無 ORM）。"""
import os
import sqlite3
from contextlib import contextmanager

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  account TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS payees (
  account TEXT PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  category TEXT NOT NULL,
  purpose_label TEXT
);

-- 受款行經同業照會回覆的可疑態樣（示範資料）。查無資料或空陣列＝回覆無異常紀錄
CREATE TABLE IF NOT EXISTS payee_account_intel (
  account TEXT PRIMARY KEY,
  suspicious_patterns TEXT NOT NULL DEFAULT '[]',
  replied_at TEXT,
  note TEXT NOT NULL DEFAULT '模擬資料：受款行經同業照會機制回覆的結果'
);

CREATE TABLE IF NOT EXISTS transfers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  payee_account TEXT NOT NULL,
  payee_name TEXT NOT NULL,
  amount INTEGER NOT NULL,
  transfer_date TEXT NOT NULL,
  memo TEXT
);

CREATE TABLE IF NOT EXISTS einvoice_records (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  merchant TEXT NOT NULL,
  amount INTEGER NOT NULL,
  invoice_date TEXT NOT NULL,
  is_installment INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS installments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  merchant TEXT NOT NULL,
  monthly_amount INTEGER NOT NULL,
  remaining_months INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS gov_accounts (
  account TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '模擬資料'
);

CREATE TABLE IF NOT EXISTS licensed_broker_accounts (
  account TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '模擬資料'
);

CREATE TABLE IF NOT EXISTS claim_rules (
  claim_key TEXT PRIMARY KEY,
  option_text TEXT NOT NULL,
  purpose TEXT NOT NULL,
  knowledge_full TEXT NOT NULL,
  knowledge_short TEXT NOT NULL,
  check_type TEXT NOT NULL,
  check_target TEXT,
  check_hit_text TEXT NOT NULL,
  check_miss_text TEXT NOT NULL,
  sort_order INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS hotlines (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  phone TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '模擬資料'
);

CREATE TABLE IF NOT EXISTS intents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  envelope_json TEXT NOT NULL,
  approved INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_payments (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  intent_id INTEGER NOT NULL,
  proposal_code TEXT NOT NULL,
  amount INTEGER NOT NULL,
  status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS one_time_exceptions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  intent_id INTEGER NOT NULL,
  proposal_code TEXT NOT NULL,
  amount INTEGER NOT NULL,
  source_verification_id INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (intent_id, proposal_code)
);

-- 第二幕：AI 助理（全部為示範資料）
CREATE TABLE IF NOT EXISTS agent_mandates (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  agent_type TEXT NOT NULL,
  payment_method TEXT NOT NULL,
  allowed_merchant_policy TEXT NOT NULL,
  per_payment_limit INTEGER NOT NULL,
  total_limit INTEGER,
  item_constraints_json TEXT,
  tolerance REAL NOT NULL DEFAULT 0.05,
  expires_at TEXT NOT NULL,
  created_at TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '示範資料',
  confirm_each_payment INTEGER NOT NULL DEFAULT 0
);

-- 業者名稱別名（比對授權清單與登記表前先正規化）
CREATE TABLE IF NOT EXISTS biller_aliases (
  alias TEXT PRIMARY KEY,
  biller TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '示範資料'
);

-- 模擬：欄位比照警政署開放資料「165反詐騙諮詢專線_遭停止解析涉詐網站」
CREATE TABLE IF NOT EXISTS domain_registrations (
  domain TEXT PRIMARY KEY,
  registered_on TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '模擬資料'
);

CREATE TABLE IF NOT EXISTS reported_scam_domains (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  roc_year_month TEXT NOT NULL,
  domain TEXT NOT NULL,
  site_type TEXT NOT NULL,
  legal_basis TEXT NOT NULL,
  applicant_unit TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '模擬資料：非真實 165 名單'
);

CREATE TABLE IF NOT EXISTS official_billers (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  biller TEXT NOT NULL,
  merchant_name TEXT NOT NULL,
  domain TEXT NOT NULL,
  never_sends_links INTEGER NOT NULL DEFAULT 0,
  note TEXT NOT NULL DEFAULT '示範資料'
);

CREATE TABLE IF NOT EXISTS bill_records (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  biller TEXT NOT NULL,
  period TEXT NOT NULL,
  amount INTEGER NOT NULL,
  status TEXT NOT NULL,
  paid_at TEXT,
  note TEXT NOT NULL DEFAULT '示範資料'
);

CREATE TABLE IF NOT EXISTS inbox_emails (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  sender_name TEXT NOT NULL,
  sender_email TEXT NOT NULL,
  subject TEXT NOT NULL,
  body TEXT NOT NULL,
  payment_link TEXT,
  hidden_text TEXT,
  simulated_injection INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL DEFAULT 'pending',
  note TEXT NOT NULL DEFAULT '示範資料'
);

CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  venue TEXT NOT NULL,
  event_date TEXT NOT NULL,
  face_value INTEGER NOT NULL,
  real_name INTEGER NOT NULL DEFAULT 1,
  note TEXT NOT NULL DEFAULT '示範資料'
);

CREATE TABLE IF NOT EXISTS official_ticket_platforms (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  domain TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '示範資料'
);

-- 第二幕 Audit Log：一次性核准（approve_once）與擴大授權（expand_scope）
CREATE TABLE IF NOT EXISTS agent_audit_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  action TEXT NOT NULL,
  agent_type TEXT NOT NULL,
  verification_id INTEGER NOT NULL,
  fingerprint TEXT NOT NULL,
  detail_json TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '示範資料'
);

CREATE TABLE IF NOT EXISTS verification_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  scenario TEXT NOT NULL,
  source TEXT NOT NULL,
  request_json TEXT NOT NULL,
  intent_json TEXT,
  decision TEXT NOT NULL,
  risk_level TEXT NOT NULL,
  intent_match_json TEXT NOT NULL,
  evidence_json TEXT NOT NULL,
  recommended_action TEXT NOT NULL,
  llm_source TEXT NOT NULL,
  llm_calls INTEGER NOT NULL DEFAULT 0,
  multiple REAL,
  typical_amount REAL,
  context_question TEXT,
  purpose TEXT,
  follow_up_personal_account INTEGER,
  claim TEXT,
  knowledge TEXT,
  conclusion TEXT,
  block_reason TEXT,
  proposal_code TEXT,
  parent_verification_id INTEGER,
  user_action TEXT,
  postponed_until TEXT,
  cancelled_at TEXT,
  override_at TEXT,
  confirm_statement INTEGER
);
"""

# 既有資料庫補欄位（CREATE TABLE IF NOT EXISTS 不會更新舊表）
_MIGRATIONS = (
    ("agent_mandates", "confirm_each_payment", "INTEGER NOT NULL DEFAULT 0"),
    ("verification_logs", "override_at", "TEXT"),
    ("verification_logs", "confirm_statement", "INTEGER"),
)


def get_connection() -> sqlite3.Connection:
    """開啟連線（Row 工廠、啟用 busy timeout）。呼叫端負責關閉。

    check_same_thread=False：FastAPI 同步端點在 thread pool 執行。
    每次呼叫都建立新連線，不跨執行緒共用。
    """
    parent = os.path.dirname(config.DB_PATH)
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def connect():
    """with db.connect() as conn: 成功時 commit，例外時 rollback，離開時關閉。"""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema() -> None:
    """建立所有資料表（已存在則略過）。"""
    conn = get_connection()
    try:
        conn.executescript(SCHEMA)
        for table, column, coltype in _MIGRATIONS:
            cols = {r["name"] for r in conn.execute(f'PRAGMA table_info("{table}")')}
            if column not in cols:
                conn.execute(f'ALTER TABLE "{table}" ADD COLUMN "{column}" {coltype}')
        conn.commit()
    finally:
        conn.close()


def ensure_db() -> bool:
    """資料庫檔不存在時自動建立 schema。回傳是否為新建立。"""
    created = not os.path.exists(config.DB_PATH)
    init_schema()
    return created


def reset_schema() -> None:
    """刪除所有資料表後重建（供 seed.reset_and_seed 使用）。"""
    conn = get_connection()
    try:
        names = [
            r["name"]
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        for name in names:
            conn.execute(f'DROP TABLE IF EXISTS "{name}"')
        conn.commit()
    finally:
        conn.close()
    init_schema()
