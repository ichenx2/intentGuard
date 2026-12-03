"""Seed_Script：清除並重建所有資料表，寫入固定的虛構資料。

用法（於 backend/ 目錄）：python -m seed
全部為常數，不使用隨機值或當天日期，重複執行結果相同。
"""
import db

NOTE = "模擬資料"
USER_ID = "lin_xiaomei"

USERS = [(USER_ID, "林小美", "000-0000-1111-222")]

PAYEES = [
    ("000-1111-2222-001", "房東王先生", "landlord", "繳房租"),
    ("000-1111-2222-002", "模擬水電公司", "utility", "繳水電費"),
    ("000-1111-2222-003", "阿傑", "friend", "朋友轉帳"),
    ("000-1111-2222-004", "小雯", "friend", "朋友轉帳"),
]

_ACC = {name: acc for acc, name, _, _ in PAYEES}

# (date, payee_name, amount, memo)；共 11 筆，總額 46,350，平均約 4,213.64
_TRANSFERS = [
    ("2026-09-05", "房東王先生", 12000, "房租"),
    ("2026-10-05", "房東王先生", 12000, "房租"),
    ("2026-11-05", "房東王先生", 12000, "房租"),
    ("2026-09-10", "模擬水電公司", 1680, "水電費"),
    ("2026-10-10", "模擬水電公司", 2150, "水電費"),
    ("2026-11-10", "模擬水電公司", 1920, "水電費"),
    ("2026-09-18", "阿傑", 500, "朋友轉帳"),
    ("2026-10-02", "小雯", 800, "朋友轉帳"),
    ("2026-10-22", "阿傑", 1200, "朋友轉帳"),
    ("2026-11-14", "小雯", 600, "朋友轉帳"),
    ("2026-11-22", "阿傑", 1500, "朋友轉帳"),
]
TRANSFERS = [(USER_ID, _ACC[n], n, amt, d, memo) for d, n, amt, memo in _TRANSFERS]

EINVOICES = [(USER_ID, "購物平台", 1500, "2026-11-28", 0, "電子發票載具（模擬）")]

GOV_ACCOUNTS = [
    ("700-0001-0000-001", "模擬地方檢察署", NOTE),
    ("700-0001-0000-002", "模擬刑事警察局", NOTE),
    ("700-0001-0000-003", "模擬調查局", NOTE),
]

BROKER_ACCOUNTS = [
    ("700-0002-0000-001", "模擬證券公司交割帳戶", NOTE),
    ("700-0002-0000-002", "模擬投信基金帳戶", NOTE),
]

# claim_key, option_text, purpose, knowledge_full, knowledge_short,
# check_type, check_target, check_hit_text, check_miss_text, sort_order
CLAIM_RULES = [
    ("cancel_installment", "客服說訂單被設成分期，要轉帳解除", "follow_official_instruction",
     "解除分期不需要轉帳，任何要求轉帳解除分期的說法都是詐騙話術。",
     "解除分期不需轉帳", "table_empty", "installments", "查無分期設定", "查到分期設定", 1),
    ("police_supervised_account", "檢警說帳戶涉案，要轉到監管帳戶", "follow_official_instruction",
     "檢警不會要求民眾轉帳到任何帳戶，更不會要求轉入「監管帳戶」。",
     "檢警不會要求轉帳", "account_not_in_list", "gov_accounts", "非政府機關帳戶", "為政府機關帳戶", 2),
    ("bank_verify_account", "銀行人員要驗證帳戶", "follow_official_instruction",
     "銀行不會要求民眾轉帳來驗證帳戶，驗證只會透過官方 App 或臨櫃進行。",
     "銀行不會要求轉帳驗證", "none", None, "此說法無需查核資料", "此說法無需查核資料", 3),
    ("investment_teacher", "投資老師說入金就能獲利", "investment",
     "合法投資不會要求民眾把錢轉到個人帳戶，也沒有保證獲利。",
     "合法投資不轉個人戶", "account_not_in_list", "licensed_broker_accounts",
     "非合法券商帳戶", "為合法券商帳戶", 4),
    ("marketplace_prepay", "網拍賣家要求私下先匯款", "shopping",
     "正規平台交易不需要私下匯款，應透過平台的付款機制。",
     "正規平台不需私下匯款", "no_matching_einvoice", "einvoice_records",
     "發票查無對應交易", "發票有對應交易", 5),
    ("relative_new_number", "親友換了新號碼，急著借錢", "repay_known_person",
     "親友換號碼借錢，應先用舊號碼或當面確認，不要直接轉帳。",
     "換號碼借錢先確認", "not_in_payees", "payees", "收款人非常用對象", "收款人為常用對象", 6),
]

HOTLINES = [("官方客服（示範）", "0800-000-123", NOTE)]

_CHECK_TYPES = {"none", "table_empty", "account_not_in_list", "no_matching_einvoice", "not_in_payees"}
_SCENARIO2_ACCOUNT = "000-1234-5678-901"


def _validate() -> None:
    assert len(CLAIM_RULES) == 6
    for r in CLAIM_RULES:
        assert r[5] in _CHECK_TYPES, r[0]
        for text in (r[4], r[7], r[8]):
            assert len(text) <= 15, f"{r[0]}: 「{text}」超過 15 字"
    for acc, _, _ in GOV_ACCOUNTS + BROKER_ACCOUNTS:
        assert acc != _SCENARIO2_ACCOUNT


def reset_and_seed() -> None:
    """清除所有資料表、重建 schema，並寫入 seed 資料。"""
    _validate()
    db.reset_schema()
    with db.connect() as conn:
        conn.executemany("INSERT INTO users (id, name, account) VALUES (?,?,?)", USERS)
        conn.executemany(
            "INSERT INTO payees (account, name, category, purpose_label) VALUES (?,?,?,?)", PAYEES)
        conn.executemany(
            "INSERT INTO transfers (user_id, payee_account, payee_name, amount, transfer_date, memo)"
            " VALUES (?,?,?,?,?,?)", TRANSFERS)
        conn.executemany(
            "INSERT INTO einvoice_records (user_id, merchant, amount, invoice_date, is_installment, source)"
            " VALUES (?,?,?,?,?,?)", EINVOICES)
        conn.executemany(
            "INSERT INTO gov_accounts (account, name, note) VALUES (?,?,?)", GOV_ACCOUNTS)
        conn.executemany(
            "INSERT INTO licensed_broker_accounts (account, name, note) VALUES (?,?,?)", BROKER_ACCOUNTS)
        conn.executemany(
            "INSERT INTO claim_rules (claim_key, option_text, purpose, knowledge_full, knowledge_short,"
            " check_type, check_target, check_hit_text, check_miss_text, sort_order)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)", CLAIM_RULES)
        conn.executemany("INSERT INTO hotlines (name, phone, note) VALUES (?,?,?)", HOTLINES)


if __name__ == "__main__":
    reset_and_seed()
    print("Seed 完成：已清除並重建資料庫（全部為模擬資料）。")
