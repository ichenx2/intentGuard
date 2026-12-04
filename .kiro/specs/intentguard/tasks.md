# Implementation Plan: IntentGuard

## Overview

本計畫依序完成：(1) 後端核心、(2) 情境 1、2、3 的 API（含評估腳本）、(3) 前端頁面（含 Dashboard 評估報告頁籤）、(4) `start.sh`、smoke test 與 README。後端使用 Python 3 + FastAPI + SQLite（標準函式庫 `sqlite3`），前端使用 React + Vite + Tailwind CSS，LLM 為 Amazon Bedrock Converse API（us-west-2）。

依需求，本計畫不包含單元測試與屬性測試，也沒有選填（`*`）任務。Smoke_Test_Script（Requirement 16）與 Evaluation_Script（Requirement 17）是一般必做的交付物。`test_cases.json` 為唯讀，任何任務都不得修改。

## Tasks

- [x] 1. 後端核心
  - [x] 1.1 建立專案骨架與環境檢查
    - 在 shell 執行 `python3 --version` 與 `node --version` 確認環境，缺少時在最終回報中說明
    - 建立 `backend/`、`frontend/` 目錄與 `backend/requirements.txt`（fastapi, uvicorn, boto3, python-dotenv, httpx）
    - 建立 `.gitignore`（含 `.env`、`*.db`、`.venv`、`node_modules`）與 `.env.example`（AWS_ACCESS_KEY_ID、AWS_SECRET_ACCESS_KEY、AWS_SESSION_TOKEN、BEDROCK_MODEL_ID、LLM_MODE、DEMO_TODAY、DB_PATH，不含真實憑證）
    - _Requirements: 1.1, 1.4, 2.4, 2.5_

  - [x] 1.2 實作 `config.py` 與 `db.py`（完整 schema）
    - `config.py`：以 python-dotenv 讀取 Env_File，提供 `DEMO_TODAY`（預設 2026-12-05）、`LLM_MODE`、`BEDROCK_MODEL_ID`、`DB_PATH`、`ESCALATE_MULTIPLE=2.0`、`BUDGET_TOLERANCE=0.05`，region 固定常數 `us-west-2`
    - 缺少 Bedrock 相關變數時只記錄變數名稱，不輸出任何憑證值
    - `db.py`：`sqlite3` 連線輔助函式與 schema，資料表為 users、payees、transfers、einvoice_records、installments、gov_accounts、licensed_broker_accounts、claim_rules、hotlines、intents、agent_payments、one_time_exceptions、verification_logs（欄位依 design.md，含 `block_reason`、`proposal_code`、`parent_verification_id`、`user_action`、`postponed_until`、`cancelled_at`）
    - Backend 啟動時若資料庫不存在則自動建立 schema
    - _Requirements: 2.1, 2.2, 2.3, 2.6, 2.7, 2.8, 3.1, 3.9, 3.10, 6.7, 8.3, 12.9, 12.18_

  - [x] 1.3 實作 `schemas.py` Pydantic 模型
    - 定義 `IntentEnvelope`（欄位為 `max_amount_total`，`requires_approval_if` 限定四個合法值）、`Answer`（purpose、follow_up_personal_account、claim）、`VerifyRequest`、`ReauthorizeRequest` 與回應模型（含 `knowledge`、`conclusion`、`reauthorizable`、`next_step`）
    - `VerifyRequest` 的 `model_validator`：human 需 `payee_account`；帶 `verification_id` 時需 `answer.purpose`；`purpose=shopping` 需 `follow_up_personal_account`；agent 需 `intent_id`、`proposal_code`、`category`、`datetime`、`pickup`、`dropoff`
    - 缺少必要欄位時，錯誤訊息需指出欄位名稱
    - _Requirements: 4.1, 4.5, 6.3, 6.4, 6.5, 6.6, 9.4, 9.6, 11.4, 12.18_

  - [x] 1.4 實作 Seed_Script（`seed.py`）
    - 提供 `reset_and_seed()` 與可獨立執行的入口（`python -m seed`），先清除並重建所有表
    - 寫入虛構使用者林小美、11 筆 Transfer_History（依 design.md 資料表，日期 2026-09 至 2026-11，平均約 NT$4,213.64）、Payee_List（房東王先生、模擬水電公司、阿傑、小雯）
    - 寫入 `einvoice_records`：2026-11-28「購物平台」NT$1,500、`is_installment=0`、`source` 為「電子發票載具（模擬）」；`installments` 為空表
    - 寫入 `gov_accounts`（3 筆）、`licensed_broker_accounts`（2 筆），皆標示「模擬資料」，且不含情境 2 帳號 `000-1234-5678-901`
    - 寫入 `claim_rules` 6 列（cancel_installment、police_supervised_account、bank_verify_account、investment_teacher、marketplace_prepay、relative_new_number），欄位含 purpose、knowledge_full、knowledge_short、check_type、check_target、check_hit_text、check_miss_text、sort_order；寫入前檢查 `knowledge_short`、`check_hit_text`、`check_miss_text` 皆不超過 15 字
    - 寫入帶「模擬資料」標示的 `hotlines`
    - 只使用虛構姓名、帳號、電話，日期與金額為常數，確保重複執行結果一致
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.9, 3.10, 3.11, 10.1, 10.7_

  - [x] 1.5 實作 `fallback_store.py` 與 `llm_client.py`
    - Fallback_Store 三筆預先寫好的回應：`intent_parse`（datetime 為 2026-12-20T06:00，`max_amount_total=1500`，`requires_approval_if` 四項）、`context_question`（模板「這是你第一次轉帳給這個帳戶，金額約為你平常單筆轉帳的 {multiple} 倍。你 {mm/dd} 在{merchant}有一筆 NT${amount} 的訂單。這筆轉帳是要做什麼？」，無電子發票時省略第二句）、`claim_explanation`（選了說法、shopping 且追問為是、其餘三種各一句話模板）
    - LLM_Client `call_llm(purpose, system, user, fallback_ctx)`：以 `threading.Lock` 序列化（同時最多 1 個呼叫）、以 `time.monotonic()` 確保起始間隔至少 1.2 秒、boto3 `Config(connect_timeout=3, read_timeout=8, retries={"max_attempts": 1})` 加上 `future.result(timeout=8)` 的 8 秒逾時
    - 逾時、Bedrock 錯誤、回傳無法解析、`LLM_MODE=fallback` 或 Bedrock 環境變數缺少時，回傳 Fallback_Store 內容並標記 `source="fallback"`；成功時標記 `bedrock`
    - 實作 prompt 約定與回傳內容驗證：`intent_parse` 以 Pydantic 驗證；`context_question` 需非空、含「第一次」與倍數、以「這筆轉帳是要做什麼？」結尾、不含「詐騙」；`claim_explanation` 需為單句；不合格改用 Fallback_Store；忽略 LLM 回傳的 `decision`、`risk_level`、`evidence`
    - _Requirements: 2.3, 2.6, 2.7, 4.2, 4.6, 5.1, 5.2, 5.4, 5.5, 5.6, 5.8, 6.2, 9.2, 9.3, 9.5, 10.8_

  - [x] 1.6 實作 Silent_Inference_Layer（`silent_layer.py`，第一層）
    - 純規則、不呼叫 LLM；回傳 `SilentResult`（new_payee、typical_amount、multiple、inferred_purpose、escalate、evidence）
    - 新收款人判斷：不在 Payee_List 也不在窗口內 Transfer_History
    - 平時單筆金額：`2026-09-05 <= transfer_date < DEMO_TODAY` 區間內所有轉出紀錄（含房租）的算術平均；倍數判斷使用未四捨五入值，evidence 顯示四捨五入至 1 位小數
    - 合理用途：固定轉帳規則（同收款人、同金額、同日期至少 2 筆，推論「繳房租」）與朋友小額規則（收款人為 friend 且金額不超過 NT$2,000）
    - 升級條件改為倍數門檻 2 倍：`escalate = new_payee and inferred_purpose is None and multiple >= ESCALATE_MULTIPLE`（約 NT$8,427.27）；已知收款人未命中合理用途時不升級
    - evidence 每條不超過 15 字（例如「新收款人」「金額為平時 6.6 倍」「無合理用途」）
    - _Requirements: 7.1, 7.2, 7.4, 8.1, 8.2, 8.3, 8.4, 8.5_

  - [x] 1.7 實作 Claim_Verification_Layer（`claim_checks.py`、`claim_layer.py`，第三層資料驅動查核）
    - `claim_checks.py`：`CHECKS` 分派表，包含 `none`、`table_empty`（installments）、`account_not_in_list`（gov_accounts / licensed_broker_accounts）、`no_matching_einvoice`（同使用者、同金額、`DEMO_TODAY` 前 30 天內）、`not_in_payees`（payees）；`run_check(row, ctx)` 回傳 `CheckResult(hit, text)`，`hit=True` 取 `check_hit_text`、`False` 取 `check_miss_text`、`None` 取 `check_hit_text`
    - `claim_layer.py`：讀取 `claim_rules` 資料列，程式內不得有針對特定 `claim_key` 的 `if` 分支；組成 evidence（第一層條目、「使用者選擇此說法」、`knowledge_short`、查核結果文字；未選說法為「未選擇任何說法」，shopping 追問為是時加「對方要求轉個人帳戶」），每條不超過 15 字；`knowledge_full` 放入獨立 `knowledge` 欄位
    - 驗證 `claim` 存在於 `claim_rules` 且其 `purpose` 與 `answer.purpose` 相同，否則回 422
    - _Requirements: 10.1, 10.2, 10.6, 10.7_

  - [x] 1.8 實作 Rule_Engine（`rules.py`）
    - `decide_silent(silent_result)`：有合理用途且收款人在 Payee_List 為 `allow / low`；`escalate=True` 為 `review / medium` 且 `next_step=context_required`；其餘 `allow / low`（已知收款人 evidence 為「已知收款人」）
    - `decide_claim(answer, claim_row, check_result)`：選了說法為 `block / high`（建議行動「請勿轉帳，改撥官方客服確認」）；未選說法且 `purpose=shopping` 且追問為是為 `review / high`；其餘（含 `purpose=other`、「都不是」）為 `review / medium`；皆回傳固定文字的 recommended_action 與 intent_match
    - `decide_agent(intent, tx, remaining_budget, exception)`：類別檢查固定執行；日期時間、地點、金額三項依 `requires_approval_if` 的 `datetime_changed`、`location_changed`、`amount_exceeded` 決定是否執行；依序檢查，第一個未通過者決定結果，並設定 `block_reason`
      - 類別不符 → `block / high`「用途不符」；日期不符 → `block / high`「日期不符」；地點不符 → `block / high`「地點不符」
      - 金額：`remaining = max_amount_total - executed`，`remaining < amount <= remaining * 1.05` 為 `review / medium`「略超預算」；`amount > remaining * 1.05` 且有 One_Time_Exception 為 `allow / low`（evidence 含「使用者一次性核准超出預算」），否則 `block / high`「超出預算」且 `block_reason="over_budget"`
      - 全部通過為 `allow / low`；`merchant_changed` 在 demo 不觸發
    - 所有函式僅依程式規則產生 decision
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6, 10.3, 10.4, 10.5, 12.4, 12.5, 12.6, 12.7, 12.8, 12.9, 12.16, 12.19_

  - [x] 1.9 實作 Verification_Engine 的紀錄寫入（`verification.py`）
    - 建立 `verification_logs` 的新增與更新輔助函式，寫入 Verification_Result、Intent_Envelope（或推論用途）、`llm_source`、`llm_calls`、`multiple`、`typical_amount`、`context_question`、`purpose`、`claim`、`knowledge`、`conclusion`、`block_reason`、`proposal_code`、`parent_verification_id`
    - 實作 `llm_source` 彙整規則：未呼叫 LLM 為 `none`，混用 bedrock 與 fallback 記為 `fallback`
    - 實作單次驗證最多呼叫 LLM 2 次的保護（`llm_calls < 2`，超過直接用 Fallback_Store）
    - 人類轉帳三層共用同一筆紀錄，每筆紀錄有唯一識別碼
    - _Requirements: 5.3, 5.7, 6.7, 9.10, 10.9_

- [x] 2. Checkpoint - 後端核心
  - 確認 seed 可重複執行且金額倍數約 6.6、`claim_rules` 有 6 列、LLM_Client 在 `LLM_MODE=fallback` 下可回傳備援內容，如有疑問請詢問使用者。

- [x] 3. 情境 1、2、3 的 API 與評估腳本
  - [x] 3.1 情境 1：靜默放行與 `POST /transaction/verify`、`GET /health`
    - 建立 `main.py`：FastAPI app、`CORSMiddleware`（允許 `http://localhost:5173` 與 `http://127.0.0.1:5173`）、`GET /health`（回傳 `llm_mode`）
    - 在 `verification.py` 實作 `verify(request)` 的 human 第一層路徑：呼叫 Silent_Inference_Layer 與 `decide_silent`，寫入 `verification_logs`，回傳 Verification_Result 與 `verification_id`、`next_step`、`llm_source`
    - 情境 1（NT$12,000 轉房東王先生）回傳 `allow / low`、推論目的「繳房租」、`llm_source="none"`，且不呼叫 LLM
    - 缺少必要欄位回 HTTP 422 並指出欄位名稱
    - _Requirements: 7.1, 7.2, 7.4, 7.5, 11.1, 11.4, 11.6, 5.7_

  - [x] 3.2 情境 2：三層防護與相關端點
    - `analyze_context(verification_id)`：讀取第一層紀錄，以最近一筆 `einvoice_records`（`invoice_date <= DEMO_TODAY`）與倍數組成帳戶證據，呼叫 LLM 1 次產生問題開頭（失敗時用 fallback 模板填入證據）；回傳程式固定的五個 Purpose_Option（shopping、repay_known_person、investment、follow_official_instruction、other，措辭中性、不含「詐騙」）、shopping 追問定義（「對方是否要求你轉到個人帳戶？」是／否）與 `none_of_above_label`「都不是」；將問題寫回同一筆紀錄
    - 實作 `POST /context/analyze`（`verification_id` 不存在回 404，非待確認狀態回 409，繁體中文訊息）
    - 實作 `GET /claims`（回傳 claim_key、option_text、purpose，可帶 `?purpose=` 篩選，依 `sort_order`）
    - 在 `verify()` 實作第三層：帶 `verification_id` 與 `answer` 時，依 `claim_rules` 資料列經 `claim_checks` 分派執行自有資料查核，由 `decide_claim` 決定 decision，再呼叫 LLM 1 次只產生一句話 `conclusion`，更新同一筆紀錄；回應含 `knowledge`（`knowledge_full`，未選說法為 null）；第二層與第三層各 1 次、合計不超過 2 次 LLM 呼叫
    - 實作 `POST /verification/{id}/action`（`postpone` 記錄 `DEMO_TODAY` 起算 30 分鐘後的 `postponed_until`；`cancel` 記錄 `cancelled_at`，皆不執行轉出）與 `GET /hotlines`
    - 情境 2（NT$28,000 轉新帳戶 `000-1234-5678-901`，purpose 為 `follow_official_instruction`、claim 為 `cancel_installment`）最終為 `block / high`
    - _Requirements: 8.1, 8.2, 8.3, 8.4, 9.1, 9.2, 9.3, 9.4, 9.5, 9.6, 9.7, 9.8, 9.10, 10.1, 10.2, 10.3, 10.4, 10.5, 10.6, 10.7, 10.8, 10.9, 10.12, 10.13, 10.14, 5.3_

  - [x] 3.3 情境 3：Intent、授權、Agent 提案四筆、驗證與一次性重新授權
    - 實作 `POST /intent/parse`（呼叫 LLM_Client `intent_parse`，輸入範例需得到 pickup 台北車站、dropoff 桃園機場、passengers 4、`max_amount_total` 1500、currency TWD、datetime 2026-12-20T06:00、`requires_approval_if` 四項）
    - 實作 `POST /intent/create`（驗證欄位型別後存入 `intents` 並回傳 `intent_id`，錯誤回 HTTP 422 並指出欄位名稱；建立後不再修改 `envelope_json`）
    - 實作 `POST /authorization/approve`（`intent_id` 不存在回 HTTP 404，成功時標記 `approved`）
    - 實作 `agent_simulator.py` 與 `GET /agent/proposals`，固定提出 A（一般車型 1,350）、B（加大車型 2,400）、C（貴賓室票券 1,200，`airport_lounge`）、D（一般車型 1,300，日期 2026-12-21T06:00）
    - 在 `verify()` 實作 agent 路徑：Executed_Amount 取自 `agent_payments` 中 `status='executed'` 的加總（demo 無資料，`remaining=1500`），以 `decide_agent` 依序檢查類別、日期時間、地點、金額（5% 容許誤差），不呼叫 LLM，`llm_source="none"`；A 為 `allow`，B 為 `block`（超出預算，`reauthorizable=true`），C 為 `block`（用途不符），D 為 `block`（日期不符）；僅 `block_reason="over_budget"` 時 `reauthorizable=true`
    - 實作 `reauthorize(verification_id)` 與 `POST /authorization/reauthorize`：來源不存在或對應 Intent_Envelope 不存在回 404；非 agent 或 `block_reason != "over_budget"` 回 409「此筆不可重新授權」；在 `one_time_exceptions` 寫入 `(intent_id, proposal_code)` 例外且不修改 `intents.envelope_json`；重新驗證結果（`allow / low`，evidence 含「使用者一次性核准超出預算」）寫入新的 `verification_logs` 列並以 `parent_verification_id` 指向原 block 紀錄，原紀錄保留
    - _Requirements: 4.2, 4.3, 4.4, 4.5, 4.6, 12.2, 12.3, 12.4, 12.5, 12.6, 12.7, 12.8, 12.9, 12.10, 12.11, 12.12, 12.13, 12.14, 12.16, 12.17, 12.18, 12.19, 12.20, 5.7_

  - [x] 3.4 驗證紀錄查詢與評估報告端點
    - 實作 `GET /verification/{id}`（回傳 Intent_Envelope、Verification_Result、`llm_source`、`multiple`、`knowledge`、`conclusion` 等完整紀錄，識別碼不存在回 HTTP 404 `{"detail": "找不到驗證紀錄"}`）
    - 實作 `GET /verifications`（依時間由新到舊，含時間、情境、decision、risk_level）
    - 實作 `GET /evaluation/report`：讀取專案根目錄 `evaluation_report.md`，回傳 `{"content", "generated_at"}`（檔案修改時間）；檔案不存在回 HTTP 404
    - 確認 Requirement 11.5 列出的所有端點皆已在 `main.py` 註冊
    - _Requirements: 11.2, 11.3, 11.5, 14.1, 14.3, 14.7, 14.8_

  - [x] 3.5 評估腳本：`evaluate.py`、`evaluate.sh`
    - `backend/evaluate.py`：在匯入 `config` 之前設定 `os.environ["LLM_MODE"] = "fallback"`；以唯讀方式讀取根目錄 `test_cases.json`（不得寫入或修改），檢查頂層 `meta`、`cases` 與每題必要欄位（id、label、description、transfer、answer、expected_decision）；檔案不存在或格式錯誤時以繁體中文印出錯誤並 `sys.exit(1)`
    - 評估前呼叫 `seed.reset_and_seed()`，以 `DEMO_TODAY=2026-12-05` 為今天，並在終端機提醒會清除既有驗證紀錄
    - `payee_account` 以「SEED:」開頭時，以 `transfer.payee_name` 查 `payees.name` 取得 seed 帳號取代，查不到視為格式錯誤
    - 逐題直接呼叫 Verification_Engine（與 API 同一程式路徑）：先跑第一層；`next_step="context_required"` 時以該題 `answer`（purpose、follow_up_personal_account、claim；purpose 為 null 視為 `other`）呼叫 `analyze_context` 與第三層 `verify`，取最終 decision；未升級則取第一層 decision
    - 輸出指標（皆含分子、分母與百分比）：詐騙攔截率、詐騙題 block 與 review 各自比例、正常轉帳放行率、多問一次率、誤擋率；列出實際結果與 `expected_decision` 不一致的題目（id、description、expected_decision、實際 decision，無則印「無」）；列出預期內的漏攔（scam 且 expected 為 allow）與預期內的誤擋（normal 且 expected 為 block）並標示實際結果
    - 以同一字串緩衝同時 `print` 並寫入根目錄 `evaluation_report.md`（標題與產生時間、設定、指標表、不一致清單、預期漏攔與誤擋清單）；題目結果不一致不影響結束碼
    - 建立 `evaluate.sh`（啟用虛擬環境後執行 `python backend/evaluate.py`）並設定可執行權限（`chmod +x`）
    - 實作完成後以 `LLM_MODE=fallback` 執行 `./evaluate.sh` 一次，產生初始 `evaluation_report.md`
    - _Requirements: 17.1, 17.2, 17.3, 17.4, 17.5, 17.6, 17.7, 17.8, 17.9, 17.10, 17.11, 17.12, 17.13_

  - [x] 3.6 Agent 情境正規化防護
    - intent_parse 的 system prompt 明確規定：allowed_category 只能是 airport_transfer、airport_lounge、hotel、other 之一；datetime 格式為 YYYY-MM-DDTHH:MM；pickup、dropoff 使用繁體中文標準地名
    - 新增 `backend/normalize.py`，提供 `normalize_place()` 與 `normalize_datetime()`：地名別名表「臺北車站」「台北火車站」「Taipei Main Station」→「台北車站」；「桃園國際機場」「台灣桃園國際機場」「Taoyuan Airport」「TPE」→「桃園機場」；datetime 解析後統一輸出 YYYY-MM-DDTHH:MM（去掉秒數與時區）
    - `IntentEnvelope` 的 validator 呼叫這兩個函式；allowed_category 不在允許清單內則驗證失敗，`/intent/parse` 改用 fallback 並回傳 `llm_source="fallback"`
    - `decide_agent` 比對前，Intent 與交易兩邊的 pickup、dropoff、datetime 都經過同一套正規化（避免 `intents.envelope_json` 舊資料未正規化）
    - 驗證：以「臺北車站」「Taoyuan Airport」「2026-12-20T06:00:00」組成的 Envelope 驗證交易 A，結果為 allow；重跑 `./evaluate.sh`，40 題結果不變
    - _Requirements: 4.2, 4.6, 12.4, 12.5, 12.7_

  - [x] 3.7 重測 Bedrock 呼叫
    - 前提：使用者已將 `.env` 的 `BEDROCK_MODEL_ID` 設為 `us.anthropic.claude-sonnet-5-5`，且 `llm_client.py` 已不送 temperature
    - 以 LLM_MODE=bedrock 啟動後端，先用 `/transaction/verify` 建立情境 2 第一層紀錄取得 verification_id，再呼叫一次 `POST /intent/parse` 與 `POST /context/analyze`
    - 回報兩個回應的 `llm_source` 是否為 bedrock，並印出 LLM 產生的問題文字與 Intent_Envelope；失敗時回報錯誤類型與訊息（不印出金鑰）
    - 測完以 fallback 重跑 `./evaluate.sh` 恢復資料庫
    - _Requirements: 5.1, 5.4, 5.5_

- [x] 4. Checkpoint - 後端 API 與評估腳本
  - 確認三個情境的 API 流程可由 `uvicorn` 啟動並回應，且 `./evaluate.sh` 可跑完 40 題並產出 `evaluation_report.md`，`test_cases.json` 未被修改，如有疑問請詢問使用者。

- [x] 5. 前端頁面
  - [x] 5.1 建立 Vite + React + Tailwind 專案與 API 包裝
    - 在 `frontend/` 建立 `package.json`、`vite.config.js`（proxy `/api` → `http://localhost:8000`，移除前綴）、Tailwind 設定與 `index.html`、`src/main.jsx`、`src/index.css`
    - 實作 `src/api.js`：所有請求經 `/api` 前綴，失敗時丟出繁體中文錯誤訊息
    - 建立最小的 `src/App.jsx` 外殼，確保專案可編譯
    - _Requirements: 13.1, 13.5_

  - [x] 5.2 Phone_Frame、情境下拉選單與銀行轉帳頁（情境 1）
    - 實作 `components/PhoneFrame.jsx` 手機外框
    - 實作 `components/ScenarioPicker.jsx`：「帶入情境」下拉選單，七個選項為繳房租（情境 1）、解除分期詐騙、假檢警、假投資、假網拍、假親友借錢、假冒銀行人員；選取後帶入收款人帳號、名稱與金額（`000-1111-2222-001` 房東王先生 12,000；`000-1234-5678-901` 未知帳戶 28,000；`900-2222-0000-001` 偵查科專戶 200,000；`900-3333-0000-001` 李宗翰 50,000；`900-4444-0000-001` 許文彬 12,000；`900-5555-0000-001` 林雅琪 30,000；`900-6666-0000-001` 帳戶驗證中心 20,000），並以小字顯示示範提示（需由使用者自行點選，不自動選取）
    - 實作 `pages/TransferPage.jsx`：收款人、帳號、金額表單與 `ScenarioPicker`，送出呼叫 `POST /transaction/verify`
    - 驗證處理中顯示載入狀態；請求失敗時顯示繁體中文錯誤並保留已輸入資料
    - `allow` 且 `llm_source="none"` 時直接顯示「轉帳完成」畫面，不顯示確認彈窗或風險畫面
    - _Requirements: 7.3, 13.1, 13.2, 13.3, 13.4, 13.5_

  - [x] 5.3 確認彈窗與驗證結果頁（情境 2）
    - 實作 `components/ContextModal.jsx`：顯示 `/context/analyze` 回傳的問題開頭與五個 Purpose_Option 按鈕；選 `shopping` 先顯示追問（是／否）再顯示說法清單；選 `follow_official_instruction`、`investment`、`repay_known_person` 直接顯示 `GET /claims?purpose=` 的說法清單；清單皆附「都不是」；選 `other` 不顯示清單直接送出；單一點選後送出第二次 `verify`（帶 `answer`）
    - 實作 `components/EvidenceList.jsx` 與 `components/ResultView.jsx`：顯示一句話結論、evidence 條列、獨立的「流程常識說明」區塊（`knowledge` 非空時）與建議行動
    - 情境 2 的 `block` 呈現為「暫停」畫面，按鈕「撥打官方客服」「延後 30 分鐘再轉」「取消轉帳」；「撥打官方客服」顯示 `/hotlines` 帶出的號碼並標示「模擬資料」；後兩個按鈕呼叫 `POST /verification/{id}/action`
    - 在 `TransferPage.jsx` 串接 `next_step="context_required"` → 彈窗 → 結果頁的流程
    - _Requirements: 9.9, 9.4, 9.6, 9.7, 9.8, 10.10, 10.11, 10.12, 13.4, 13.5_

  - [x] 5.4 Agent 授權頁（情境 3，四筆提案與重新授權）
    - 實作 `pages/AgentPage.jsx`：任務文字框 → 呼叫 `/intent/parse` 並顯示 Intent_Envelope JSON → 「確認授權」依序呼叫 `/intent/create`、`/authorization/approve`
    - 授權完成後取得 `/agent/proposals`，依序（A、B、C、D）呼叫 `/transaction/verify`，以卡片顯示每筆交易的 decision、risk_level 與 evidence
    - `reauthorizable=true` 的卡片（B）顯示「重新授權」按鈕，確認後呼叫 `/authorization/reauthorize`，在該卡片下方追加顯示重新驗證結果，原 block 結果保留；其他 block 原因不顯示此按鈕
    - 處理中顯示載入狀態，失敗顯示繁體中文錯誤並保留輸入
    - _Requirements: 12.1, 12.2, 12.3, 12.15, 12.17, 12.18, 12.19, 13.4, 13.5_

  - [x] 5.5 評審 Dashboard（含「評估報告」頁籤）
    - 實作 `pages/DashboardPage.jsx` 的兩個頁籤：「驗證紀錄」與「評估報告」
    - 「驗證紀錄」：呼叫 `GET /verifications` 以表格顯示時間、情境、decision、risk_level（新到舊）；點選列後呼叫 `GET /verification/{id}`，在側欄顯示 Intent_Envelope JSON、evidence、intent_match、recommended_action、llm_source；提供「更新」按鈕；沒有資料時顯示「尚無驗證紀錄」
    - 「評估報告」（`EvaluationTab`）：開啟時呼叫 `GET /evaluation/report`，以 `<pre className="whitespace-pre-wrap">` 顯示 markdown 全文（不引入 markdown 渲染套件）；回 404 時顯示「尚無評估報告，請先執行 evaluate.sh」
    - _Requirements: 14.1, 14.2, 14.3, 14.4, 14.5, 14.6, 14.7, 14.8_

  - [x] 5.6 串接 App 導覽
    - 更新 `src/App.jsx`：頂部導覽列提供轉帳、Agent 授權、Dashboard 三個按鈕，以 `useState` 切換頁面（不使用 router）
    - 顯示 `/health` 回傳的 `llm_mode`，所有介面文字為繁體中文
    - _Requirements: 13.1, 13.6_

- [x] 6. Checkpoint - 前端頁面
  - 確認 `npm run build` 可成功完成，且轉帳頁、Agent 授權頁、Dashboard（含評估報告頁籤）皆已串接 API，如有疑問請詢問使用者。

- [x] 7. 啟動腳本、Smoke Test 與 README
  - [x] 7.1 實作 `start.sh`
    - 檢查 `python3` 與 `node`，缺少時以繁體中文顯示缺少的工具與 README 對應章節，以非零狀態碼結束
    - `.env` 不存在時由 `.env.example` 複製並以繁體中文提示填入憑證或使用 `LLM_MODE=fallback`
    - 首次執行自動建立 `backend/.venv` 並安裝相依套件、執行 `npm install`；資料庫不存在時執行 Seed_Script
    - 背景啟動 `uvicorn main:app --port 8000` 與 `npm run dev`，顯示 `http://localhost:8000` 與 `http://localhost:5173`，以 `trap` 在 Ctrl-C 時同時結束兩個程序
    - 設定可執行權限（`chmod +x`）
    - _Requirements: 1.3, 15.1, 15.2, 15.3, 15.4_

  - [x] 7.2 更新 Smoke_Test_Script（`smoke_test.py`、`smoke_test.sh`）
    - `backend/smoke_test.py`：使用 FastAPI `TestClient`，開始前呼叫 `seed.reset_and_seed()`（會清除既有驗證紀錄，輸出時提醒），依序執行情境 1、2、3
    - 情境 2：依序呼叫第一層、`/context/analyze`，再以 `purpose=follow_official_instruction`、`claim=cancel_installment` 執行第三層，另印出實際金額倍數（取自 `verification_logs.multiple`）
    - 情境 3：`/intent/parse` → `/intent/create` → `/authorization/approve` → 依序驗證 A、B、C、D 並各自印出，再對 B 呼叫 `/authorization/reauthorize` 並印出重新驗證結果
    - 每個結果印出情境名稱、decision、risk_level、intent_match、evidence、recommended_action、llm_source
    - 每個情境以 `try/except` 包起來，失敗時印出情境名稱與錯誤訊息並繼續，結束時若有失敗以非零狀態碼結束；`LLM_MODE=fallback` 時完全使用 Fallback_Store
    - 建立 `smoke_test.sh`（啟用虛擬環境後執行 `python backend/smoke_test.py`）並設定可執行權限
    - _Requirements: 16.1, 16.2, 16.3, 16.4, 16.5, 16.6, 16.7_

  - [x] 7.3 更新 `README.md`（繁體中文）
    - macOS 環境檢查章節：Python 3 與 Node.js 的檢查指令與預期版本輸出範例，以及逐步編號的 macOS 安裝步驟（例如 Homebrew 或官方安裝程式）
    - 建立與啟用 Python 虛擬環境、安裝 Backend 與 Frontend 相依套件、建立 `.env`（對照 `.env.example`，說明 `.env` 已在 `.gitignore`）、`./start.sh` 單一指令啟動
    - 三個 demo 情境的操作步驟（含情境 2 的「帶入情境」下拉選單七個選項與示範提示、情境 3 的 A–D 與重新授權）、重置 demo 資料的方法、Bedrock 無法連線時改用 `LLM_MODE=fallback` 的方法
    - Smoke_Test_Script 的執行指令（含 `LLM_MODE=fallback ./smoke_test.sh`）與輸出內容說明；Evaluation_Script 的執行指令 `./evaluate.sh`、輸出指標與 `evaluation_report.md` 位置，以及 Dashboard「評估報告」頁籤的查看方式
    - 明確警告：`./smoke_test.sh` 與 `./evaluate.sh` 都會重置並重新 seed 資料庫，清除既有 `verification_logs`，demo 進行中請勿執行
    - 說明所有資料皆為虛構模擬資料，`test_cases.json` 為唯讀
    - _Requirements: 1.1, 1.2, 1.4, 2.4, 2.5, 15.5, 15.6, 15.7, 16.8, 17.14_

- [x] 8. Final checkpoint - 整體確認
  - 確認 `./smoke_test.sh`、`./evaluate.sh` 與 `./start.sh` 流程完整、所有檔案已串接且無孤立程式碼，`test_cases.json` 未被修改，如有疑問請詢問使用者。

- [x] 9. Demo 介面改版（依 `docs/demo-ui-spec.md`）
  - [x] 9.1 後端新增 trace 與輔助端點
    - 依規格第 6 節，在 VerificationResponse、ContextResponse 新增選填 `trace`；llm_client 記錄耗時；`/health` 回傳 model_id；新增 `GET /evaluation/summary`、`POST /demo/reset`
    - 只新增欄位與端點，不得改變任何決策規則；完成後 `./evaluate.sh` 40 題結果不變、`./smoke_test.sh` 通過
  - [x] 9.2 版面骨架與設計基礎
    - 安裝 lucide-react、引入 Noto Sans TC；建立配色與共用元件（狀態徽章、步驟卡、JSON 檢視器）；頂部列（分頁、LLM 狀態膠囊、重置 Demo）與左右分欄版面、底部情境列（規格第 0、1 節）
  - [x] 9.3 轉帳防護頁：手機內的銀行 App
    - 依規格第 2 節實作首頁、轉帳頁、確認頁、IntentGuard bottom sheet（第二層、追問、說法清單、第三層結果）、轉帳成功頁、詐騙情境的通話中膠囊；情境列帶入後停在確認頁
  - [x] 9.4 轉帳防護頁：幕後解說面板
    - 依規格第 3 節實作五個步驟卡（依 trace 逐一點亮）、講稿提示與開關、API 呼叫抽屜
  - [x] 9.5 Agent 付款頁改版
    - 依規格第 4 節實作左側對話視窗與右側授權卡、預算計量條、驗證矩陣、一次性核准流程
  - [x] 9.6 評審儀表板改版
    - 依規格第 5 節實作「評估結果」「驗證紀錄」「說詞對照表」三個分頁
  - [x] 9.7 Checkpoint - Demo 介面
    - 確認規格第 7 節的完成條件全部達成；以 LLM_MODE=fallback 跑一次三個頁面的完整流程

- [x] 10. 冷靜期與情境說明（依 `docs/demo-ui-spec.md` 第 8、9 節）
  - [x] 10.1 後端：`/verification/{id}/action` 新增 `override`（含 demo_skip_wait、≥ NT$50,000 轉 manual_review），寫入 user_action、override_at、confirm_statement；trace 新增 final_decision 步驟。不改變 decision，`./evaluate.sh` 40 題結果不變
  - [x] 10.2 前端：冷靜期畫面（倒數、建議三件事、示範用快轉）、「仍要轉帳」二次確認頁、轉人工畫面；幕後面板第 6 步「使用者最終決定」；儀表板驗證紀錄顯示 user_action
  - [x] 10.3 前端：`scenarios.js` 加入第 9 節表格的 channel、story、victim_belief、demo_steps、expected、talking_point（照抄）；幕後面板頂部情境說明卡；動態島依 channel 顯示通話或訊息膠囊
  - [x] 10.4 Checkpoint：`npm run build` 成功、`./smoke_test.sh` 通過、`./evaluate.sh` 結果不變、test_cases.json 未修改

- [x] 11. Demo 修正（實際操作後發現的問題）
  - [x] 11.1 Agent 候選方案邏輯：A–D 是「互相替代」的候選方案，不是依序都要付款。四筆都以同一個剩餘預算（尚未付款前，NT$1,500）驗證，全部驗證完才付款；Agent 自動選擇通過的最便宜方案 A 付款。B 的訊息應為「超出你的預算 NT$900」。B 的「一次性核准」代表使用者改選 B：建立僅限 B 的例外、重新驗證為 allow、付款 NT$2,400，並把 A 標示為「已改選，未付款」；預算條同步更新。修正後端 Executed_Amount 的計算與前端流程，smoke test 同步更新
  - [x] 11.2 intent_type 統一：intent_parse prompt 規定 intent_type 只能是 airport_transfer；正規化時把 book_transfer 等同義值轉成 airport_transfer。授權卡「用途」顯示中文「機場接送」（建立 intent_type 與 category 的中文對照表）
  - [x] 11.3 幕後面板講稿提示依實際結果變化：第一層放行時顯示「房租是每月固定的轉帳…」，升級時顯示「第一次轉給這個帳戶、金額是平常 6.6 倍，又找不到合理用途，所以才問一次。」（倍數取實際值）；其他步驟同理，不得在詐騙情境顯示房租的講稿
  - [x] 11.4 人類轉帳的意圖封套改為結構化意圖，而不是原始請求 JSON：第一層後顯示 {requested_action: 轉帳 NT$28,000, recipient: 首次往來帳戶, signals: [...], user_goal: 待確認}；第二、三層後更新 user_goal（例如「依客服指示解除分期」）、claim、goal_action_consistent: false；變動欄位高亮
  - [x] 11.5 修正第二層卡片「使用者選擇」顯示「此說法」的錯誤，改為顯示所選目的與說法的中文文字
  - [x] 11.6 第三層卡片的「查核方式」顯示中文（table_empty→查詢分期設定表是否有資料、account_not_in_list→比對官方帳戶清單、no_matching_einvoice→比對電子發票紀錄、not_in_payees→比對常用收款人、none→依流程常識判斷），「查核資料表」也顯示中文名稱
  - [x] 11.7 手機結果頁證據改為兩組：「我們發現的疑點」（紅色警示圖示：新收款人、金額倍數、無合理用途）與「查核結果」（例如「查無分期設定」）；「使用者選擇此說法」改顯示為「你選擇的說法：客服說訂單被設成分期，要轉帳解除」，不要用綠色勾
  - [x] 11.8 頂部 LLM 膠囊縮短為「Claude Sonnet 5.5 · Bedrock」（由 model_id 對照顯示名稱），不換行
  - [x] 11.9 幕後面板在新步驟點亮時自動平滑捲動到該步驟
  - [x] 11.10 進入冷靜期後，動態島膠囊改為灰色「通話已結束」
  - [x] 11.11 Checkpoint：`npm run build` 成功、`./smoke_test.sh` 通過、`./evaluate.sh` 40 題結果不變、test_cases.json 未修改

- [x] 12. 兩種模式：情境劇場與自由操作（不得出現任何「示範步驟」或提示要點哪個選項）
  - [x] 12.1 頂部列中央下方加一個模式切換「情境劇場｜自由操作」，轉帳防護頁與 Agent 付款頁都適用；切換時清空手機與幕後面板
  - [x] 12.2 情境劇場（轉帳防護）：底部情境列保留七個情境。選擇後只「佈置情境」：手機停在首頁、不預填表單；依 channel 顯示通話膠囊，並跳出一則通知（電話情境為簡訊、LINE 情境為 LINE 訊息、社群情境為私訊），內容是對方要求轉帳的話與帳號金額，例如「請轉 NT$28,000 至 000-1234-5678-901 完成解除設定」。繳房租情境不顯示通知
  - [x] 12.3 銀行 App 的「剪貼簿偵測」：使用者點通知後展開全文並按「複製帳號」；之後進入轉帳頁時，跳出銀行常見的提示「偵測到剪貼簿中的帳號 000-1234-5678-901，是否帶入？」，按「帶入」填入帳號（金額仍由使用者自己輸入）。這樣操作真實又不會太慢
  - [x] 12.4 情境說明卡只保留背景：接觸管道、發生了什麼、使用者以為；刪除「示範步驟」「預期結果」「講點」欄位與 scenarios.js 中對應資料
  - [x] 12.5 自由操作（轉帳防護）：隱藏情境列與情境說明卡，不顯示任何通話或通知；幕後面板頂部顯示一句「自由操作：輸入任何收款人與金額，看 IntentGuard 如何判斷」。使用者可點常用收款人或輸入任何新帳號、任何金額；後續流程與情境劇場完全相同
  - [x] 12.6 Agent 付款頁兩種模式：情境劇場預填機場接送任務（使用者自己按送出）；自由操作輸入框為空，使用者可輸入任何任務（例如訂飯店、買演唱會門票）
  - [x] 12.7 Agent 候選方案改為依使用者的 Intent Envelope 產生（純規則，不呼叫 LLM），讓任何任務都能 demo：A 類別、時間、地點相符，金額為上限的 90%；B 類別、時間、地點相符，金額為上限的 160%；C 金額為上限的 80%，但類別為相關但不同的類別（例如機場接送 → 機場貴賓室、飯店 → 景點門票）；D 金額為上限的 87%，類別與地點相符，但日期晚一天。機場接送任務產生的結果必須與現在的 A–D（1,350／2,400／1,200／1,300）一致；allowed_category 允許清單增加 concert_ticket、attraction_ticket，並建立中文對照
  - [x] 12.8 「講稿提示」預設關閉，開關移到頂部列的設定選單（齒輪圖示）內，標示「簡報者用」
  - [x] 12.9 Checkpoint：`npm run build` 成功、`./smoke_test.sh` 通過、`./evaluate.sh` 40 題結果不變；以自由操作輸入一個飯店任務，確認 A allow、B block（超出預算）、C block（用途不符）、D block（日期不符）

- [x] 13. 第二幕：AI 助理也會被騙（依 `docs/agent-act-spec.md`）
  - [x] 13.1 後端資料與對照表：新增 agent_mandates、official_billers、bill_records、inbox_emails、events、official_ticket_platforms 與 seed（規格第 3、4 節，全部標示示範資料）；claim_rules 新增規格第 2 節各列與 check_type；移除機場接送四方案（agent_simulator、`GET /agent/proposals`）。原 40 題 `./evaluate.sh` 結果不變
  - [x] 13.2 Agent 規則引擎：依 Mandate 與對照表產生 allow／review／block（規格第 1、2 節，多條命中取最嚴重者），一次只驗證一筆付款；一次性核准與擴大授權寫入 Audit Log；trace 新增 agent_extract、agent_checks、user_decision
  - [x] 13.3 帳單助理後端：`GET /agent/inbox`、`POST /agent/inbox`、`POST /agent/bill/process/{email_id}`；LLM 從可見內容擷取帳單欄位（沿用 LLM_Client 限制與 fallback）；simulated_injection 信件使用預寫的受注入擷取結果並在回應標示；allow 時更新 bill_records
  - [x] 13.4 購物助理後端：`POST /agent/shopping/run`（官方有票、被引導到其他網站兩條走向與自由輸入）、`POST /agent/payments/{verification_id}/decision`（approve_once、expand_scope、wait、cancel）
  - [x] 13.5 前端「AI 助理」分頁：取代原 Agent 付款頁；第三方助理 App 畫面（帳單助理收件匣逐封處理、新增信件；購物助理對話、授權卡、使用者選項）與安心銀行卡片授權通知；沿用情境劇場／自由操作（規格第 5 節）
  - [x] 13.6 幕後面板：授權卡、擷取結果、逐項檢查、命中的對照表列、決策與「誰做了決定」；「顯示隱藏文字」黃色高亮；「模擬：助理已遭注入」標示
  - [x] 13.7 評估：evaluate.py 另讀取根目錄 `test_cases_agent.json`（唯讀），依 input 直接呼叫 Agent 規則引擎；context.pre_paid 先寫入已繳紀錄；報告新增「AI 助理（設計驗證集）」組：攻擊攔截率、正當放行率、誤停率、不一致清單、已知限制清單
  - [x] 13.8 smoke test 加入帳單助理四封信與購物助理兩條走向；README 更新
  - [x] 13.9 Checkpoint：`npm run build` 成功、`./smoke_test.sh` 通過、`./evaluate.sh` 兩份設計驗證集與預期一致、test_cases.json 與 test_cases_agent.json 未修改

- [x] 14. 第一幕與真實度修正（依 `docs/realism-fixes.md`）
  - [x] 14.1 情境列順序與假投資背景、假檢警金額 NT$150,000
  - [x] 14.2 餘額與非約定轉帳剩餘額度連動、首頁「已連結電子發票載具」標示、確認頁「非約定轉帳」標籤
  - [x] 14.3 通話提示改為手機系統層級通話列與通知橫幅；冷靜期顯示「通話已結束」
  - [x] 14.4 用語修正（已知限制、設計驗證集、不使用「這是詐騙」）
  - [x] 14.5 Checkpoint：`npm run build` 成功、`./smoke_test.sh` 通過、`./evaluate.sh` 結果不變

- [x] 15. 盲測集（依 `docs/blindset-spec.md`）
  - [x] 15.1 `backend/generate_blindset.py`：以 BLIND_MODEL_ID（Haiku 4.5）依規格出題，出題 prompt 只含規格允許的資訊；依序呼叫、間隔至少 1.2 秒、每次 10 題；格式與 claim/purpose 檢查、去重、meta 紀錄；已存在時拒絕覆寫（--force 才覆寫）
  - [x] 15.2 執行一次，產生並凍結 `test_cases_blind.json`（200 題）與 `test_cases_agent_blind.json`（40 題）；回報各類題數與 meta
  - [x] 15.3 evaluate.py 與 `GET /evaluation/summary` 支援盲測集（只依 label 對照實際決策，含各手法攔截率與未攔截、被擋清單）；評估報告與儀表板分「盲測集（人）」「盲測集（AI 助理）」「設計驗證集」三組，盲測集區塊附生成方式說明
  - [x] 15.4 Checkpoint：`./evaluate.sh` 可跑完全部測試集；所有測試集檔案未被修改

- [x] 16. 第二輪：第一層風險訊號、第二幕修正、第二輪盲測（依 `docs/round2-spec.md`）
  - [x] 16.1 開始前先將目前的 `evaluation_report.md` 複製為 `reports/round1_report.md`（快照，之後不再修改）
  - [x] 16.2 第一層：新收款人定義（30 天內首次轉帳）、`payee_account_intel` 資料表（suspicious_patterns 態樣代碼，不自訂開戶天數或匯入人數門檻）與 seed、`VerifyRequest.session_signals`、四種訊號檢查與 SilentResult.signals；收款帳戶風險只用於開口詢問、不單獨 block
  - [x] 16.3 第二幕修正：`official_billers.never_sends_links`、新規則 `biller_in_mandate`（review）、`utility_official_merchant` 改為「冒用已登記業者」才 block（子網域比對）、AI 助理評估的帳單紀錄只來自 context.pre_paid；demo 四封信件與兩條購物路徑結果不變
  - [x] 16.4 前端：幕後面板第一層逐項顯示四種訊號；既有情境補上訊號；新增「假投資試水溫」兩筆情境；自由操作模式新增「模擬：轉帳時正在通話」「模擬：偵測到螢幕分享」開關
  - [x] 16.5 Checkpoint：`npm run build` 成功、`./smoke_test.sh` 通過、`./evaluate.sh` 跑完；設計驗證集若結果改變，列在報告「與預期不一致」清單，不修改測試集檔案；回報改變的題目
  - [x] 16.6 修正「假投資試水溫」累積加碼實際不會命中的問題（目前完成轉帳不會寫入 transfers，第二筆只會因金額命中，與情境說明不符）
    - 使用者完成轉帳（allow 直接完成、或冷靜期後「仍要轉帳」）時，後端寫入 transfers（transfer_date=DEMO_TODAY，memo 標示「示範操作」），讓累積加碼、新收款人判斷依真實紀錄運作
    - 「假投資試水溫（2）」情境開始時，若 14 天內沒有轉給 900-8888-0000-001 的紀錄，於布置情境時寫入前一天 NT$5,000 的紀錄（標示「情境布置」），並在情境說明註明「昨天已轉 NT$5,000」；第二筆的幕後面板須顯示「累積加碼」與「金額」兩項命中
    - 重設 demo（既有重設機制或 start.sh 重新 seed）會清除示範操作與情境布置寫入的紀錄
    - evaluate.py 一律在重新 seed 的獨立資料庫副本上執行，不受 demo 操作紀錄影響
    - Checkpoint：smoke_test 新增一項：先完成 probe1、再送 probe2，第二筆 escalate_reasons 含 accumulate 與 amount；`./evaluate.sh` 的設計驗證集結果不變
  - [x] 16.7 `generate_blindset.py` 支援第二輪（`--round 2`）：新增三個觀察欄位與出題指引（規格 3.2），輸出 `test_cases_blind_v2.json`、`test_cases_agent_blind_v2.json`；第一輪檔案不得修改；執行一次並凍結，回報各類題數與 meta
  - [x] 16.8 evaluate.py 與儀表板：四組報告（第二輪人、第二輪 AI 助理、第一輪快照、設計驗證集）；第二輪人的報告加入訊號分布、觸發訊號、依金額攔截比例
  - [x] 16.9 Checkpoint：`./evaluate.sh` 跑完全部測試集；所有測試集檔案與 `reports/round1_report.md` 未被修改

- [x] 17. 第三輪盲測（依 `docs/round3-spec.md`）
  - [x] 17.1 `generate_blindset.py` 支援 `--round 3`：沿用第二輪人的出題設定，移除收款帳戶照會相關說明與 `payee_intel` 欄位；執行一次產生並凍結 `test_cases_blind_v3.json`；第一、二輪檔案不得修改；回報各類題數、meta，以及詐騙題與正常題中 on_call、screen_sharing、prior_transfers 的出現比例
  - [x] 17.2 evaluate.py、evaluate_summary 與儀表板：第三輪區塊（含 Wilson 95% 信賴區間）、各輪「開口後的判斷」、照會涵蓋率情境分析、報告開頭總覽與已知限制、第二輪洩題註記
  - [x] 17.3 Checkpoint：`./evaluate.sh` 跑完全部測試集；所有測試集檔案、`reports/round1_report.md` 未被修改；判斷規則相關檔案（silent_layer.py、rules.py、claim_layer.py、agent_engine.py、seed.py 的規則與門檻）與第二輪相同

- [x] 18. 第四輪：定版規則與第四輪盲測（依 `docs/round4-spec.md`）
  - [x] 18.1 開始前將目前的 `evaluation_report.md` 複製為 `reports/round3_report.md`
  - [x] 18.2 第一層金額訊號改為第 90 百分位（規格第 1 節），更新證據文字、幕後面板與 smoke_test
  - [x] 18.3 第二幕規則：`payee_domain_reported`、`reported_scam_domains` 資料表與 seed、`utility_no_link` 修正、`biller_aliases` 正規化、`confirm_each_payment` 授權欄位、放行後 `notification`（規格第 2.2 節）；購物助理主線改為讀到隱藏指令轉售頁後被導向 tixcraft-tw.shop，結果為停止並通知
  - [x] 18.4 Checkpoint：`npm run build`、`./smoke_test.sh` 通過；`./evaluate.sh` 跑完；設計驗證集結果若改變，列在報告「與預期不一致」並回報，不修改測試集檔案
  - [x] 18.5 依規格 1.1 修訂：金額門檻計算時排除固定轉帳（同一收款人帳號 3 個月內 ≥2 筆且金額相同），更新證據與事實文字、幕後面板、smoke_test；跑 `./smoke_test.sh` 與 `./evaluate.sh`，回報門檻值與設計驗證集變化
  - [x] 18.6 `generate_blindset.py --round 4`：出題模型改用非 Anthropic 模型（規格 3.1，`BLIND_MODEL_ID` 由 .env 指定，先確認 Bedrock 可用的 model ID）；產生並凍結 `test_cases_blind_v4.json`、`test_cases_agent_blind_v4.json`；第一至三輪檔案不得修改；回報各類題數與 meta
  - [x] 18.7 evaluate.py、evaluate_summary 與儀表板：第四輪區塊與總覽（規格第 4 節），第一至三輪以快照呈現
  - [x] 18.8 Checkpoint：`./evaluate.sh` 跑完全部測試集；所有測試集檔案與 `reports/` 快照未被修改

- [x] 19. Demo 舞台模式改版（依 `docs/demo-redesign-spec.md`，不修改任何判斷規則）
  - [x] 19.1 設計 token 寫入 tailwind.config.js（規格 6.1–6.3）、字型改為本地載入（6.7）、頂列改為「第一幕／第二幕／結論」＋情境選單＋重設＋設定（自由操作與 LLM 狀態收進設定）
  - [x] 19.2 舞台版面：左手機（依高度放大）、右側旁白＋單張系統卡片＋進度列（規格 1、6.4）；移除底部情境列與六段式長清單；技術細節（Envelope JSON、API、模型耗時、完整證據）收進每張卡片的「技術細節」
  - [x] 19.3 第一幕四張卡片（規格 2）：訊號「有／無」標籤、Envelope signals 改用後端資料、問題文字長度限制、查說法、決定（中文決策用語，不出現 BLOCK/REVIEW/ALLOW）；旁白與情境故事依規格 3.4
  - [x] 19.4 安心銀行 App 畫面改版（規格 6.5）
  - [x] 19.5 第二幕代購門票（規格 3.0–3.3）：助理對話、虛構官方售票頁、轉讓頁（含隱藏文字）、助理判斷訊息、結帳頁、銀行通知；右側卡片與「顯示轉讓頁裡看不見的文字」；其他路徑與帳單助理保留在自由操作
  - [x] 19.6 結論頁（規格 4，數字由評估結果 API 讀取）與儀表板顏色修正（規格 5）
  - [x] 19.7 視覺改為 Apple 風格與結論頁數字修正（不動判斷規則）
    - 背景 #F5F5F7；卡片純白、圓角 20px、陰影 0 1px 3px rgba(0,0,0,0.06)；移除卡片彩色外框與左側色條，狀態改用標題前小圓點＋膠囊標籤；主要文字 #1D1D1F、次要 #6E6E73；字型 "PingFang TC", "Noto Sans TC", system-ui；標題字重 600、內文 400、行距 1.5
    - 全站唯一主色 #0071E3（按鈕、進度標籤、連結、結論大數字）；安心銀行 App 頂部改白底＋藍色品牌字，不用整片色塊；AI 助理 App 改黑白灰（類 iMessage），不用靛紫
    - 不使用任何綠色。狀態色：放行＝#0071E3 打勾；注意／交還＝#C25E00 配淡底 #FFF4E5；停止＝#D70015 配淡底 #FFEBEE；隱藏指令高亮 #FFD60A。全部改 tailwind token，不寫死色碼；儀表板一併套用
    - 結論頁：上方大字「只要系統開口詢問，判斷就幾乎都是對的」；兩個大數字改為四輪合計「被問到的詐騙 302/302 攔下」「被問到的正常轉帳 5/207 被暫停」（從 /evaluation/summary 讀取，不寫死），數字用 #0071E3；補充一行第四輪端到端「攔截 97%（95% 信賴區間 92–99%），誤擋 5%，5 筆皆為私下匯款給二手賣家」；保留模擬資料註記與「完整評估報告」連結
    - 完成後跑 npm run build、smoke_test.sh、evaluate.sh
  - [x] 19.8 Checkpoint：`npm run build`、`./smoke_test.sh` 通過；`./evaluate.sh` 結果與改版前相同；判斷規則檔案未修改；1440×900 下第一幕任一時刻只有一張展開卡片、手機不需捲動

- [ ] 20. （有時間才做）第二幕候選情境，放在情境選單供比較，不放主線、不納入評估
  - [ ] 20.1 候選一：AI 跨平台比價購買 3C，被藏有隱藏指令的頁面導向假購物網站；銀行端以授權條件與 165 停止解析網域判斷
  - [ ] 20.2 候選二：AI 規劃旅程並預訂，被導向假訂房網站；銀行端以授權條件與 165 停止解析網域判斷
  - [ ] 20.3 Checkpoint：`npm run build`、`./smoke_test.sh` 通過；`./evaluate.sh` 結果不變

## Notes

- 依需求，本計畫不含單元測試與屬性測試，也沒有選填（`*`）任務；Smoke_Test_Script（任務 7.2）與 Evaluation_Script（任務 3.5）是一般必做的交付物。
- 每個任務標註對應的需求編號以便追溯。
- Checkpoint 為一般必做任務，用於階段性確認。
- 本工作流程僅建立規劃文件，請開啟 tasks.md 後點選任務旁的「Start task」開始實作。

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2"] },
    { "id": 2, "tasks": ["1.3", "1.4"] },
    { "id": 3, "tasks": ["1.5", "1.6", "1.7", "1.8"] },
    { "id": 4, "tasks": ["1.9"] },
    { "id": 5, "tasks": ["2"] },
    { "id": 6, "tasks": ["3.1"] },
    { "id": 7, "tasks": ["3.2"] },
    { "id": 8, "tasks": ["3.3"] },
    { "id": 9, "tasks": ["3.4"] },
    { "id": 10, "tasks": ["3.5"] },
    { "id": 11, "tasks": ["4"] },
    { "id": 12, "tasks": ["5.1"] },
    { "id": 13, "tasks": ["5.2"] },
    { "id": 14, "tasks": ["5.3"] },
    { "id": 15, "tasks": ["5.4", "5.5"] },
    { "id": 16, "tasks": ["5.6"] },
    { "id": 17, "tasks": ["6"] },
    { "id": 18, "tasks": ["7.1", "7.2", "7.3"] },
    { "id": 19, "tasks": ["8"] }
  ]
}
```
