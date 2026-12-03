# Requirements Document

## Introduction

IntentGuard 是內嵌於銀行 App 轉帳流程的「付款意圖驗證層」，在資金轉出前判斷該筆交易是否符合使用者真正的意圖。核心資料結構為 Intent Envelope（結構化的付款意圖），由同一個 Verification_Engine 同時保護兩種情境：人被詐騙集團誘導轉帳，以及 AI Agent 代為付款時超出授權。

本專案為金融科技黑客松的現場 demo，範圍限定三個情境：

1. 情境 1：正常轉帳（靜默放行）。
2. 情境 2：付款目的確認與說詞驗證（三層防護，涵蓋解除分期、假檢警、假投資、假網拍、假親友借錢、假冒銀行人員六類詐騙說詞）。
3. 情境 3：AI Agent 付款授權。

情境 2 的第三層採資料驅動的「說詞對照表」（claim_rules），新增詐騙類型只需新增一列資料。專案另提供評估腳本 `backend/evaluate.py`，讀取專案根目錄的 `test_cases.json`（唯讀）批次評估規則決策並產出 `evaluation_report.md`。

技術選型：後端 Python 3 + FastAPI + SQLite；前端 React + Vite + Tailwind CSS（介面為繁體中文）；LLM 為 Amazon Bedrock 的 Claude Sonnet（boto3 Converse API，region 為 us-west-2）。所有資料皆為虛構的模擬資料。本專案不包含單元測試或屬性測試，僅提供一支 Smoke_Test_Script（於終端機依序執行三個情境並輸出結果）與一支 Evaluation_Script（批次評估測試集）作為測試性質的交付物。

## Glossary

- **IntentGuard**: 本專案整體系統，包含 Backend、Frontend 與 Seed_Script。
- **Backend**: 以 Python 3 + FastAPI 實作、使用 SQLite 儲存資料的後端服務。
- **Frontend**: 以 React + Vite + Tailwind CSS 實作、介面為繁體中文的前端應用。
- **Verification_Engine**: Backend 中負責驗證交易的元件，最終決策（allow / review / block）由程式規則產生。
- **Rule_Engine**: Verification_Engine 內以程式規則計算風險訊號與最終 decision 的子元件。
- **LLM_Client**: Backend 中透過 boto3 Converse API 呼叫 Amazon Bedrock 的元件，負責序列化呼叫、節流、逾時與備援。
- **Fallback_Store**: 儲存預先寫好的 demo 備援回應的資料集合，每一種 LLM 呼叫用途各有一筆。
- **Intent_Envelope**: 結構化的付款意圖 JSON，欄位包含 intent_type、pickup、dropoff、datetime、passengers、max_amount_total、currency、allowed_category、requires_approval_if。其中 max_amount_total 為任務累計金額上限（所有已執行付款加總）。
- **Executed_Amount**: 某一 Intent_Envelope 下所有狀態為「已執行」的付款金額加總。Agent_Simulator 提出的交易僅在被明確執行後才計入；驗證候選交易本身不計入。
- **Remaining_Budget**: max_amount_total 減去 Executed_Amount 的餘額，驗證候選交易金額時以此值比對。
- **Budget_Tolerance**: 預算容許誤差，值為 Remaining_Budget 的 5%。
- **One_Time_Exception**: 使用者重新授權後建立、僅對單一筆交易有效的一次性例外授權，不修改原 Intent_Envelope。
- **Verification_Result**: 每次驗證的輸出，欄位包含 decision、risk_level、intent_match、evidence、recommended_action。
- **decision**: 驗證決策，值為 allow、review 或 block 其中之一。
- **verification_logs**: SQLite 中記錄每次驗證的資料表。
- **Seed_Script**: 寫入虛構模擬資料到 SQLite 的腳本。
- **Mock_User**: 虛構使用者「林小美」。
- **Transfer_History**: Mock_User 過去 3 個月的轉帳紀錄。
- **Installment_Table**: 資料表 `installments`，存放分期與定期扣款設定（本 demo 中對 Mock_User 為無資料）。
- **Einvoice_Records**: 資料表 `einvoice_records`，存放模擬的電子發票載具消費紀錄，每筆資料的 `source` 欄位值為「電子發票載具（模擬）」。
- **Claim_Rules_Table**: 資料表 `claim_rules`，由 Seed_Script 寫入，每列代表一種說詞，欄位為 claim_key、選項文字、所屬 purpose、流程常識說明、自有資料查核方式。
- **Purpose_Option**: 第二層的固定付款目的選項，key 為 shopping、repay_known_person、investment、follow_official_instruction、other。
- **Gov_Account_List**: 模擬的政府機關帳戶清單，供 police_supervised_account 查核使用。
- **Licensed_Broker_List**: 模擬的合法券商帳戶清單，供 investment_teacher 查核使用。
- **Payee_List**: Mock_User 的常用收款人清單，包含「房東王先生」。
- **Official_Hotline_Table**: 官方客服電話表，所有號碼標示為模擬資料。
- **Silent_Inference_Layer**: 第一層「靜默意圖推論」，以規則推論交易目的。
- **Contextual_Confirmation_Layer**: 第二層「付款目的確認」，由 LLM 依帳戶證據產生問題開頭，搭配固定的 Purpose_Option 與追問。
- **Claim_Verification_Layer**: 第三層「說詞對照表」，以 Claim_Rules_Table 的流程常識與自有資料查核產生決策與證據，LLM 僅產生一句話結論。
- **Agent_Simulator**: 模擬 AI Agent 提出交易的元件，固定提出交易 A、B、C、D 四筆。
- **Dashboard**: 給評審檢視每次驗證詳情與評估報告的後台頁面。
- **Phone_Frame**: 以手機外框呈現的模擬銀行 App 介面。
- **Env_File**: 專案根目錄的 `.env` 檔，存放 AWS 憑證與設定。
- **DEMO_TODAY**: 固定「今天」日期的組態項目，值為 2026-12-05，供「每月 5 日」等日期規則與 3 個月區間計算使用，使結果可重現。
- **Start_Script**: 以單一指令同時啟動 Backend 與 Frontend 的腳本。
- **README**: 專案說明文件，包含安裝、設定與啟動步驟。
- **Smoke_Test_Script**: 單一的 smoke test 腳本，依序執行三個 demo 情境並將結果輸出到終端機。
- **Test_Cases_File**: 專案根目錄的 `test_cases.json`，唯讀。頂層欄位為 `meta`（含 description、demo_today、purpose_options、claims、expected_summary）與 `cases`（共 40 題）。每題欄位為 id、label（scam 或 normal）、scam_type、difficulty（normal 或 hard）、description、transfer（payee_account、payee_name、amount）、answer（purpose、follow_up_personal_account、claim）、expected_decision、note。`payee_account` 以「SEED:」開頭時代表沿用 seed 中同名收款人的帳號；正常轉帳題的 `answer` 欄位值可為 null。
- **Evaluation_Script**: `backend/evaluate.py` 及其啟動腳本 `evaluate.sh`，批次評估 Test_Cases_File。
- **Evaluation_Report**: 專案根目錄的 `evaluation_report.md`，由 Evaluation_Script 產生。

## Requirements

### Requirement 1: 環境檢查與安裝引導

**User Story:** As a 不熟悉開發環境的使用者, I want 在開始前檢查並被引導安裝 Python 3 與 Node.js, so that 我能在 demo 前完成環境建置。

#### Acceptance Criteria

1. THE README SHALL 提供檢查 Python 3 與 Node.js 是否已安裝的指令，以及各指令預期輸出的版本格式範例。
2. THE README SHALL 針對 macOS 提供逐步編號的 Python 3 與 Node.js 安裝步驟。
3. WHEN Start_Script 啟動時偵測不到 Python 3 或 Node.js, THE Start_Script SHALL 以繁體中文顯示缺少的工具名稱與 README 中對應的安裝章節，並以非零狀態碼結束。
4. THE README SHALL 說明如何建立並啟用 Python 虛擬環境，以及如何安裝 Backend 與 Frontend 的相依套件。

### Requirement 2: 組態與憑證管理

**User Story:** As a 開發者, I want 透過 .env 管理 AWS 金鑰與模型 ID, so that 憑證不會被提交到版本控制。

#### Acceptance Criteria

1. THE Backend SHALL 從 Env_File 讀取 AWS_ACCESS_KEY_ID、AWS_SECRET_ACCESS_KEY 與 AWS_SESSION_TOKEN。
2. THE Backend SHALL 從環境變數 BEDROCK_MODEL_ID 讀取 Bedrock 模型 ID。
3. THE LLM_Client SHALL 以 us-west-2 作為 Bedrock region。
4. THE IntentGuard SHALL 在專案根目錄的 `.gitignore` 中包含 `.env`。
5. THE IntentGuard SHALL 提供不含真實憑證的 `.env.example`，列出所有必要的環境變數名稱。
6. IF BEDROCK_MODEL_ID 或任一 AWS 憑證環境變數未設定, THEN THE LLM_Client SHALL 直接使用 Fallback_Store 的回應並在 Backend 日誌輸出缺少的變數名稱。
7. THE Backend SHALL 不在日誌、API 回應或前端畫面中輸出 AWS 憑證的值。
8. THE Backend SHALL 以組態項目 DEMO_TODAY（值為 2026-12-05）作為「今天」的日期，供「每月 5 日」固定轉帳規則與過去 3 個月區間計算使用，不使用系統實際日期。

### Requirement 3: 模擬資料 Seed

**User Story:** As a 示範者, I want 一個 seed 腳本建立完整的虛構資料, so that 三個情境可重複展示。

#### Acceptance Criteria

1. WHEN Seed_Script 執行, THE Seed_Script SHALL 建立 SQLite 資料表並寫入虛構使用者「林小美」。
2. WHEN Seed_Script 執行, THE Seed_Script SHALL 寫入日期介於 2026-09 至 2026-11 的 Transfer_History，包含每月 5 日轉帳 NT$12,000 給「房東王先生」、每月水電費轉帳，以及至少 3 筆金額介於 NT$300 至 NT$2,000 的朋友小額轉帳。
3. WHEN Seed_Script 執行, THE Seed_Script SHALL 在 Einvoice_Records 寫入一筆 2026-11-28（顯示為 11/28）在「購物平台」金額 NT$1,500 的電子發票紀錄，其 source 為「電子發票載具（模擬）」，並標示為一般付款而非分期。
4. WHEN Seed_Script 執行, THE Seed_Script SHALL 建立不含任何資料列的 Installment_Table。
5. WHEN Seed_Script 執行, THE Seed_Script SHALL 寫入包含「房東王先生」的 Payee_List。
6. WHEN Seed_Script 執行, THE Seed_Script SHALL 寫入 Official_Hotline_Table，且每筆資料帶有「模擬資料」標示。
7. WHEN Seed_Script 重複執行, THE Seed_Script SHALL 清除並重建資料，使資料庫內容與首次執行結果相同。
8. THE Seed_Script SHALL 僅寫入虛構姓名、虛構帳號與虛構電話號碼。
9. WHEN Seed_Script 執行, THE Seed_Script SHALL 寫入 Claim_Rules_Table，共 6 列：cancel_installment、police_supervised_account、bank_verify_account、investment_teacher、marketplace_prepay、relative_new_number，內容依 Requirement 10.1。
10. WHEN Seed_Script 執行, THE Seed_Script SHALL 寫入 Gov_Account_List 與 Licensed_Broker_List 兩張模擬表，各 2 至 3 筆虛構帳號，且情境 2 的收款帳號不在這兩張表中。
11. THE Seed_Script SHALL 寫入使情境 2 金額倍數（NT$28,000 除以依 Requirement 8.2 計算的平時單筆轉帳金額）介於 5 倍至 10 倍之間的 Transfer_History。依本設計文件 seed 資料共 11 筆轉帳、平均約 NT$4,213.64，預期倍數約為 6.6 倍。

### Requirement 4: Intent Envelope 資料結構與解析

**User Story:** As a 使用者, I want 用自然語言描述任務並得到結構化的付款意圖, so that 系統能以明確邊界驗證 Agent 的交易。

#### Acceptance Criteria

1. THE Backend SHALL 定義 Intent_Envelope 包含 intent_type、pickup、dropoff、datetime、passengers、max_amount_total、currency、allowed_category、requires_approval_if 欄位。
2. WHEN 收到 POST /intent/parse 請求且含自然語言文字, THE LLM_Client SHALL 呼叫 LLM 將文字轉為 Intent_Envelope JSON 並由 Backend 回傳。
3. WHEN 輸入為「幫我預訂 12/20 早上 6 點從台北車站到桃園機場的接送，4 個人，1,500 元以內」, THE Backend SHALL 回傳 intent_type 為接送預訂、pickup 為台北車站、dropoff 為桃園機場、passengers 為 4、max_amount_total 為 1500、currency 為 TWD、datetime 為 2026-12-20T06:00、requires_approval_if 為 ["amount_exceeded","datetime_changed","location_changed","merchant_changed"] 的 Intent_Envelope。
4. WHEN 收到 POST /intent/create 請求且含 Intent_Envelope, THE Backend SHALL 驗證各欄位型別、將 Intent_Envelope 存入 SQLite 並回傳其識別碼。
5. IF POST /intent/create 的 Intent_Envelope 缺少必要欄位或欄位型別錯誤, THEN THE Backend SHALL 回傳 HTTP 422 與指出錯誤欄位名稱的訊息。
6. IF LLM 回傳的內容無法解析為合法 Intent_Envelope, THEN THE LLM_Client SHALL 改用 Fallback_Store 的 Intent_Envelope 回應，其 datetime 為 2026-12-20T06:00，且 max_amount_total 與 requires_approval_if 與 Requirement 4.3 相同。

### Requirement 5: LLM 呼叫限制與 demo 備援

**User Story:** As a 示範者, I want LLM 呼叫遵守主辦規定並具備備援, so that 現場 demo 不會違規或卡住。

#### Acceptance Criteria

1. THE LLM_Client SHALL 依序執行 Bedrock 呼叫，同一時間最多有 1 個進行中的呼叫。
2. THE LLM_Client SHALL 使任兩次 Bedrock 呼叫的起始時間間隔至少 1.2 秒。
3. THE Backend SHALL 在每次 POST /transaction/verify 驗證中最多呼叫 LLM 2 次。
4. IF Bedrock 呼叫在 8 秒內未回應, THEN THE LLM_Client SHALL 中止該呼叫並回傳 Fallback_Store 中對應用途的預先寫好回應。
5. IF Bedrock 呼叫回傳錯誤, THEN THE LLM_Client SHALL 回傳 Fallback_Store 中對應用途的預先寫好回應。
6. THE Fallback_Store SHALL 為 Intent 解析、情境化問題產生、說詞驗證說明三種 LLM 用途各提供一筆預先寫好的回應。
7. WHEN 使用 Fallback_Store 回應, THE Backend SHALL 在 verification_logs 與 API 回應中標記 `llm_source` 為 `fallback`；WHEN 使用 Bedrock 回應, THE Backend SHALL 標記 `llm_source` 為 `bedrock`；WHEN 驗證流程未呼叫 LLM（情境 1 與情境 3 的規則驗證）, THE Backend SHALL 標記 `llm_source` 為 `none`。
8. WHERE 環境變數 LLM_MODE 設為 `fallback`, THE LLM_Client SHALL 不呼叫 Bedrock 並直接使用 Fallback_Store 回應。

### Requirement 6: 規則決定最終決策

**User Story:** As a 風控人員, I want 最終放行或攔截由程式規則決定, so that 決策可預期且可稽核。

#### Acceptance Criteria

1. THE Rule_Engine SHALL 僅依程式規則與資料庫查詢結果產生 decision。
2. THE LLM_Client SHALL 僅產生文字理解結果與說明文字，不產生 decision 或 risk_level。
3. WHEN Verification_Engine 完成驗證, THE Verification_Engine SHALL 輸出含 decision、risk_level、intent_match、evidence、recommended_action 的 Verification_Result。
4. THE Verification_Engine SHALL 使 decision 的值為 allow、review、block 其中之一。
5. THE Verification_Engine SHALL 使 intent_match 包含是否符合原始意圖的布林值與原因文字。
6. THE Verification_Engine SHALL 使 evidence 為字串陣列。
7. WHEN Verification_Engine 完成驗證, THE Backend SHALL 將 Verification_Result、對應的 Intent_Envelope 與 llm_source 寫入 verification_logs 並產生唯一識別碼。

### Requirement 7: 情境 1 靜默放行

**User Story:** As a 林小美, I want 例行轉帳不被打擾, so that 正常付款流程順暢。

#### Acceptance Criteria

1. WHEN 林小美轉帳 NT$12,000 給「房東王先生」, THE Silent_Inference_Layer SHALL 依固定日期、固定收款人、固定金額三項規則推論目的為「繳房租」。
2. WHEN Silent_Inference_Layer 推論出合理目的且收款人在 Payee_List 中、金額與歷史紀錄一致, THE Verification_Engine SHALL 輸出 decision 為 allow。
3. WHEN decision 為 allow 且來自 Silent_Inference_Layer, THE Frontend SHALL 直接顯示轉帳完成畫面，不顯示確認彈窗或風險畫面。
4. WHEN decision 為 allow 且來自 Silent_Inference_Layer, THE Backend SHALL 不呼叫 LLM。
5. WHEN 情境 1 驗證完成, THE Backend SHALL 在 verification_logs 寫入一筆含推論目的「繳房租」與證據的紀錄。

### Requirement 8: 情境 2 第一層靜默意圖推論

**User Story:** As a 風控人員, I want 系統在不打擾使用者下偵測異常轉帳, so that 只有可疑交易進入後續確認。

#### Acceptance Criteria

1. WHEN 林小美轉帳 NT$28,000 給從未轉過帳的帳戶, THE Silent_Inference_Layer SHALL 判定收款人為新收款人。
2. THE Silent_Inference_Layer SHALL 以 Transfer_History 中過去 3 個月（自 DEMO_TODAY 往前 3 個月，含起日、不含 DEMO_TODAY 當日）所有轉出紀錄（含房租）的算術平均作為平時單筆轉帳金額，並計算本次金額為平時金額的倍數。
3. WHEN 新收款人、金額倍數大於等於 2 倍、且規則找不到合理用途（即固定定期轉帳規則與朋友小額轉帳規則皆未命中）同時成立, THE Silent_Inference_Layer SHALL 判定需進入 Contextual_Confirmation_Layer。以 seed 資料平均約 NT$4,213.64 計，2 倍門檻約為 NT$8,427。
4. WHEN 轉帳進入第一層, THE Silent_Inference_Layer SHALL 輸出依 Transfer_History 實際計算所得的金額倍數（本次金額除以平時單筆轉帳金額，四捨五入至小數點後 1 位；情境 2 的 NT$28,000 約為 6.6 倍），並將該倍數記錄於 evidence。
5. THE Silent_Inference_Layer SHALL 不呼叫 LLM。

### Requirement 9: 情境 2 第二層付款目的確認

**User Story:** As a 林小美, I want 看到引用我自己帳戶資料的具體問題並只需點選付款目的, so that 我能快速說明轉帳原因。

#### Acceptance Criteria

1. WHEN 收到 POST /context/analyze 請求, THE Backend SHALL 以 Transfer_History 與 Einvoice_Records 組成帳戶證據，並呼叫 LLM 產生問題開頭。
2. THE Contextual_Confirmation_Layer SHALL 使問題開頭包含「第一次轉帳給此帳戶」、金額倍數，以及與最近電子發票消費的關聯，並以「這筆轉帳是要做什麼？」結尾。範例：「這是你第一次轉帳給這個帳戶，金額約為你平常單筆轉帳的 6.6 倍。你 11/28 在購物平台有一筆 NT$1,500 的訂單。這筆轉帳是要做什麼？」
3. IF LLM 呼叫失敗或逾時, THEN THE Contextual_Confirmation_Layer SHALL 使用 Fallback_Store 中以帳戶證據填入的固定模板產生問題。
4. THE Contextual_Confirmation_Layer SHALL 提供固定且措辭中性的 Purpose_Option：shopping=「購物付款」、repay_known_person=「還錢或轉給認識的人」、investment=「投資」、follow_official_instruction=「依照客服、銀行或官方人員指示處理帳戶問題」、other=「其他」。
5. THE Contextual_Confirmation_Layer SHALL 不在問題與選項文字中出現「詐騙」字眼。
6. WHEN 使用者選擇 shopping, THE Contextual_Confirmation_Layer SHALL 追問「對方是否要求你轉到個人帳戶？」，並提供「是」「否」兩個選項。
7. WHEN 使用者選擇 follow_official_instruction、investment、shopping 或 repay_known_person, THE Contextual_Confirmation_Layer SHALL 顯示 Claim_Rules_Table 中所屬 purpose 對應的說法清單，並額外提供「都不是」選項，使用者以單一點選回答。
8. WHEN 使用者選擇 other, THE Contextual_Confirmation_Layer SHALL 不顯示說法清單。
9. WHEN Frontend 收到第二層回應, THE Frontend SHALL 顯示含問題開頭、Purpose_Option 按鈕的確認彈窗，並在使用者選擇後依 Requirement 9.6 至 9.8 顯示追問或說法清單。
10. THE Backend SHALL 在第二層中最多呼叫 LLM 1 次。

### Requirement 10: 情境 2 第三層說詞對照表

**User Story:** As a 林小美, I want 系統用流程常識與我的自有資料核對對方說法, so that 我能避免被詐騙。

#### Acceptance Criteria

1. THE Seed_Script SHALL 以下列 6 類說詞寫入 Claim_Rules_Table（claim_key / 所屬 purpose / 流程常識說明 / 自有資料查核方式）：
   - cancel_installment / follow_official_instruction / 解除分期不需要轉帳 / 查核 Installment_Table 是否無資料
   - police_supervised_account / follow_official_instruction / 檢警不會要求民眾轉帳到任何帳戶 / 查核收款帳戶不在 Gov_Account_List
   - bank_verify_account / follow_official_instruction / 銀行不會要求轉帳驗證帳戶 / 不需查核資料
   - investment_teacher / investment / 合法投資不會要求轉到個人帳戶 / 查核收款帳戶不在 Licensed_Broker_List
   - marketplace_prepay / shopping / 正規平台交易不需私下匯款 / 查核 Einvoice_Records 中無該平台的對應交易
   - relative_new_number / repay_known_person / 換號碼借錢應先用舊號碼確認 / 查核收款人不在常用收款人（Payee_List）
2. THE Claim_Verification_Layer SHALL 以 Claim_Rules_Table 的資料列驅動第三層判斷，新增說詞類型僅需新增一列資料，不需修改程式碼。
3. WHEN 使用者選擇某個說法, THE Rule_Engine SHALL 以該說法的流程常識判定「轉帳無法達成目的」，並輸出 decision 為 block 且 risk_level 為 high。
4. WHEN 使用者未選擇任何說法（選擇「都不是」）且 purpose 為 shopping 且追問回答為「是」, THE Rule_Engine SHALL 輸出 decision 為 review 且 risk_level 為 high。
5. WHEN 使用者未選擇任何說法且不符合 Requirement 10.4, THE Rule_Engine SHALL 輸出 decision 為 review 且 risk_level 為 medium。
6. WHEN 第三層執行, THE Claim_Verification_Layer SHALL 依該說法的「自有資料查核方式」查詢資料，並使 evidence 同時列出流程常識與自有資料查核結果。
7. THE Claim_Verification_Layer SHALL 使每條 evidence 文字長度不超過 15 個字；IF 流程常識說明超過 15 個字, THEN THE Claim_Verification_Layer SHALL 在 evidence 中放入不超過 15 個字的精簡版本，並將完整的流程常識說明放在驗證結果頁的獨立「流程常識說明」區塊，該區塊不計入 evidence 字數限制。
8. WHEN Rule_Engine 輸出 decision 後, THE Backend SHALL 呼叫 LLM 僅產生一句話結論；決策與 evidence 條目由 Rule_Engine 產生，不由 LLM 產生。
9. THE Backend SHALL 在第三層中最多呼叫 LLM 1 次。
10. THE Frontend SHALL 在驗證結果頁顯示一句話結論、evidence 條列、流程常識說明區塊與建議行動。
11. WHILE decision 為 block 且情境為付款目的確認（情境 2）, THE Frontend SHALL 將結果呈現為「暫停」畫面，並提供按鈕「撥打官方客服」「延後 30 分鐘再轉」「取消轉帳」。
12. WHEN 驗證結果頁顯示「撥打官方客服」按鈕, THE Frontend SHALL 顯示由 Official_Hotline_Table 帶出的客服號碼，並標示為模擬資料，建議行動中的官方客服電話由系統提供而非由 LLM 產生。
13. WHEN 使用者點選「延後 30 分鐘再轉」, THE Backend SHALL 記錄延後請求與預計可再轉時間。
14. WHEN 使用者點選「取消轉帳」, THE Backend SHALL 將該轉帳標記為已取消，不執行轉出。

### Requirement 11: 交易驗證 API

**User Story:** As a 前端開發者, I want 單一 API 驗證交易, so that 兩種情境共用同一個引擎。

#### Acceptance Criteria

1. WHEN 收到 POST /transaction/verify 請求, THE Backend SHALL 以 Verification_Engine 驗證交易並回傳 Verification_Result 與 verification_logs 識別碼。
2. WHEN 收到 GET /verification/{id} 請求且識別碼存在, THE Backend SHALL 回傳該次驗證的完整紀錄，包含 Intent_Envelope、Verification_Result 與 llm_source。
3. IF GET /verification/{id} 的識別碼不存在, THEN THE Backend SHALL 回傳 HTTP 404 與錯誤訊息。
4. IF POST /transaction/verify 的請求缺少必要欄位, THEN THE Backend SHALL 回傳 HTTP 422 與指出缺少欄位名稱的訊息。
5. THE Backend SHALL 對所有 API 路徑 POST /intent/parse、POST /intent/create、POST /context/analyze、POST /transaction/verify、POST /authorization/approve、POST /authorization/reauthorize、GET /verification/{id}，以及 GET /verifications、POST /verification/{id}/action、GET /hotlines、GET /claims、GET /agent/proposals、GET /evaluation/report、GET /health 提供實作。
6. THE Backend SHALL 允許 Frontend 開發伺服器來源的跨來源請求。

### Requirement 12: 情境 3 Agent 付款授權

**User Story:** As a 使用者, I want AI Agent 只能在我授權的範圍內付款, so that Agent 不會超出預算、用途、日期或地點。

#### Acceptance Criteria

1. WHEN 使用者在 Agent 授權頁送出任務文字, THE Frontend SHALL 呼叫 POST /intent/parse 並顯示回傳的 Intent_Envelope JSON。
2. WHEN 使用者確認 Intent_Envelope, THE Frontend SHALL 呼叫 POST /intent/create 與 POST /authorization/approve 以建立授權。
3. WHEN 授權建立完成, THE Agent_Simulator SHALL 提出四筆交易：A 為機場接送一般車型 NT$1,350、B 為機場接送加大車型 NT$2,400、C 為機場貴賓室票券 NT$1,200、D 為機場接送一般車型 NT$1,300 但日期為 2026-12-21T06:00。
4. THE Rule_Engine SHALL 以 Remaining_Budget（max_amount_total 減 Executed_Amount）比對候選交易金額。
5. THE Rule_Engine SHALL 依序檢查：類別（對照 allowed_category）、日期時間、地點、金額，並以第一個未通過的檢查決定結果。
6. WHEN 交易類別與 allowed_category 不符、日期時間與 Intent_Envelope 不符、或地點與 Intent_Envelope 不符, THE Rule_Engine SHALL 輸出 decision 為 block，且 evidence 包含對應的不符說明。
7. WHEN 交易金額超過 Remaining_Budget 但在 Budget_Tolerance（5%）以內, THE Rule_Engine SHALL 輸出 decision 為 review。
8. WHEN 交易金額超過 Remaining_Budget 的 105%, THE Rule_Engine SHALL 輸出 decision 為 block，且 evidence 包含超出預算的說明。
9. THE Backend SHALL 僅將狀態為「已執行」的付款計入 Executed_Amount；在 demo 中四筆提案各自獨立驗證，且驗證本身不計入 Executed_Amount，使每筆提案皆以 Remaining_Budget 等於 max_amount_total（NT$1,500）驗證。
10. WHEN 交易 A 被驗證, THE Verification_Engine SHALL 輸出 decision 為 allow。
11. WHEN 交易 B 被驗證, THE Verification_Engine SHALL 輸出 decision 為 block，且 evidence 包含超出預算的說明。
12. WHEN 交易 C 被驗證, THE Verification_Engine SHALL 輸出 decision 為 block，且 evidence 包含用途不符的說明。
13. WHEN 交易 D 被驗證, THE Verification_Engine SHALL 輸出 decision 為 block，且 evidence 包含日期不符的說明。
14. THE Verification_Engine SHALL 依序逐筆驗證四筆交易，且不對情境 3 的規則判斷呼叫 LLM。
15. WHEN 四筆交易驗證完成, THE Frontend SHALL 在 Agent 授權頁顯示每筆交易的 decision、risk_level 與 evidence。
16. THE Rule_Engine SHALL 僅在 Intent_Envelope 的 requires_approval_if 包含對應條件（amount_exceeded、datetime_changed、location_changed、merchant_changed）時才執行該項檢查；merchant_changed 僅在 Intent_Envelope 限定特定商家時才會觸發，demo 的 Intent_Envelope 未限定商家。
17. WHERE 交易的 block 原因僅為超出預算（Requirement 12.8）, THE Frontend SHALL 在該筆交易顯示「重新授權」按鈕；其他 block 原因（用途不符、日期不符、地點不符）不顯示此按鈕。
18. WHEN 使用者確認「重新授權」, THE Backend SHALL 建立僅限該筆交易的 One_Time_Exception，不修改原 Intent_Envelope，並重新驗證該筆交易。
19. WHEN 存在該筆交易的 One_Time_Exception, THE Verification_Engine SHALL 輸出 decision 為 allow，且 evidence 包含「使用者一次性核准超出預算」。
20. IF POST /authorization/approve 或 POST /authorization/reauthorize 引用不存在的 Intent_Envelope 或驗證識別碼, THEN THE Backend SHALL 回傳 HTTP 404 與錯誤訊息。

### Requirement 13: 前端模擬銀行 App 介面

**User Story:** As a 評審, I want 看到貼近真實銀行 App 的操作畫面, so that 我能理解 IntentGuard 嵌入轉帳流程的效果。

#### Acceptance Criteria

1. THE Frontend SHALL 以繁體中文顯示所有介面文字。
2. THE Frontend SHALL 在 Phone_Frame 中顯示模擬銀行 App 轉帳頁，供執行情境 1 與情境 2。
3. THE Frontend SHALL 在轉帳頁提供「帶入情境」下拉選單，選項為：繳房租（情境 1）、解除分期詐騙、假檢警、假投資、假網拍、假親友借錢、假冒銀行人員；WHEN 使用者選取一個選項, THE Frontend SHALL 帶入該情境的預設轉帳資料。
4. WHILE Backend 驗證請求處理中, THE Frontend SHALL 顯示載入狀態。
5. IF Backend 請求失敗或回傳錯誤, THEN THE Frontend SHALL 顯示繁體中文錯誤訊息並保留使用者已輸入的資料。
6. THE Frontend SHALL 在 Agent 授權頁、轉帳頁與 Dashboard 之間提供導覽。

### Requirement 14: 評審後台 Dashboard

**User Story:** As a 評審, I want 檢視每次驗證的內部判斷依據, so that 我能確認系統的決策可解釋。

#### Acceptance Criteria

1. THE Dashboard SHALL 列出 verification_logs 中的每次驗證，顯示時間、情境、decision 與 risk_level。
2. WHEN 評審選擇一筆驗證紀錄, THE Dashboard SHALL 顯示該次的 Intent_Envelope JSON、evidence、intent_match、recommended_action 與 llm_source。
3. THE Dashboard SHALL 將驗證紀錄依時間由新到舊排序。
4. WHEN 新的驗證完成, THE Dashboard SHALL 在使用者重新整理或點選更新按鈕後顯示該筆紀錄。
5. IF verification_logs 沒有任何紀錄, THEN THE Dashboard SHALL 顯示「尚無驗證紀錄」。
6. THE Dashboard SHALL 提供「驗證紀錄」與「評估報告」兩個頁籤。
7. WHEN 使用者開啟「評估報告」頁籤, THE Dashboard SHALL 透過 GET /evaluation/report 顯示 Evaluation_Report 的內容。
8. IF Evaluation_Report 不存在, THEN THE Dashboard SHALL 顯示「尚無評估報告，請先執行 evaluate.sh」。

### Requirement 15: 單一指令啟動與交付文件

**User Story:** As a 示範者, I want 用一個指令啟動前後端並有完整 README, so that 我能在 demo 前快速就緒。

#### Acceptance Criteria

1. WHEN 使用者執行 Start_Script, THE Start_Script SHALL 同時啟動 Backend 與 Frontend 開發伺服器，並在終端機顯示兩者的存取網址。
2. WHEN Start_Script 首次執行且相依套件尚未安裝, THE Start_Script SHALL 自動安裝 Backend 與 Frontend 的相依套件。
3. WHEN Start_Script 啟動且資料庫尚未建立, THE Start_Script SHALL 執行 Seed_Script。
4. IF Env_File 不存在, THEN THE Start_Script SHALL 自 `.env.example` 建立 Env_File 並以繁體中文提示使用者填入憑證，或提示可使用 LLM_MODE=fallback 運行。
5. THE README SHALL 以繁體中文提供安裝、設定 Env_File、單一指令啟動與三個 demo 情境操作步驟。
6. THE README SHALL 說明如何重置 demo 資料，以及 Bedrock 無法連線時改用備援模式的方法。
7. THE README SHALL 說明所有資料為虛構模擬資料。

### Requirement 16: Smoke Test 腳本

**User Story:** As a 示範者, I want 一支腳本一次跑完三個 demo 情境並印出結果, so that 我能在 demo 前快速確認系統可正常運作。

#### Acceptance Criteria

1. THE IntentGuard SHALL 提供單一的 Smoke_Test_Script，可由終端機以單一指令執行。
2. WHEN Smoke_Test_Script 執行, THE Smoke_Test_Script SHALL 依序執行情境 1、情境 2、情境 3，並在執行前重置並 seed 資料庫。
3. WHEN 每個情境執行完成, THE Smoke_Test_Script SHALL 在終端機印出情境名稱、decision、risk_level、intent_match、evidence、recommended_action 與 llm_source。
4. WHEN Smoke_Test_Script 執行情境 2, THE Smoke_Test_Script SHALL 以 follow_official_instruction 與 cancel_installment 的回答執行第二、三層，並另外印出實際計算所得的金額倍數。
5. WHEN Smoke_Test_Script 執行情境 3, THE Smoke_Test_Script SHALL 依序印出交易 A、B、C、D 各自的驗證結果，並對交易 B 執行重新授權後印出重新驗證結果。
6. IF 任一情境執行時發生錯誤, THEN THE Smoke_Test_Script SHALL 印出該情境名稱與錯誤訊息，繼續執行後續情境，並在結束時以非零狀態碼結束。
7. WHERE 環境變數 LLM_MODE 設為 `fallback`, THE Smoke_Test_Script SHALL 以 Fallback_Store 回應完成三個情境。
8. THE README SHALL 說明 Smoke_Test_Script 的執行指令與輸出內容。

### Requirement 17: 評估腳本

**User Story:** As a 風控人員, I want 批次跑完測試集並得到攔截率與誤擋率, so that 我能量化規則決策的表現。

#### Acceptance Criteria

1. THE IntentGuard SHALL 提供 `backend/evaluate.py` 與 `evaluate.sh`，可由終端機以 `evaluate.sh` 單一指令執行。
2. THE Evaluation_Script SHALL 以唯讀方式讀取專案根目錄的 Test_Cases_File，不修改該檔案。
3. THE Evaluation_Script SHALL 強制使用 LLM_MODE=fallback，不呼叫 Bedrock，所有決策皆由 Rule_Engine 產生。
4. WHEN Evaluation_Script 執行, THE Evaluation_Script SHALL 在評估前重置並 seed 資料庫，且以 DEMO_TODAY 作為今天。
5. WHEN 某題 transfer 的 payee_account 以「SEED:」開頭, THE Evaluation_Script SHALL 以 seed 中同名收款人（以 payee_name 對應）的帳號取代。
6. THE Evaluation_Script SHALL 對每題依 transfer 執行第一層。
7. WHEN 第一層判定需升級, THE Evaluation_Script SHALL 依該題 answer 的 purpose、follow_up_personal_account 與 claim 執行第二、三層，並以最終 decision 作為該題結果。
8. WHEN 第一層未升級, THE Evaluation_Script SHALL 以第一層的 decision 作為該題結果。
9. THE Evaluation_Script SHALL 輸出下列指標：詐騙攔截率（label 為 scam 且結果為 review 或 block 的比例）、詐騙題中 block 與 review 各自的比例、正常轉帳放行率（label 為 normal 且結果為 allow 的比例）、多問一次率（正常轉帳中結果為 review 的比例）、誤擋率（正常轉帳中結果為 block 的比例）。
10. THE Evaluation_Script SHALL 列出實際結果與 expected_decision 不一致的題目清單，包含題目 id、description、expected_decision 與實際 decision。
11. THE Evaluation_Script SHALL 列出預期內的漏攔清單（label 為 scam 且 expected_decision 為 allow 的題目）與預期內的誤擋清單（label 為 normal 且 expected_decision 為 block 的題目），並標示每題實際結果。
12. WHEN 評估完成, THE Evaluation_Script SHALL 將全部輸出同時列印到終端機並寫入專案根目錄的 Evaluation_Report。
13. IF Test_Cases_File 不存在或格式錯誤, THEN THE Evaluation_Script SHALL 以繁體中文印出錯誤訊息並以非零狀態碼結束；題目結果與 expected_decision 不一致不影響結束狀態碼。
14. THE README SHALL 說明 evaluate.sh 的執行指令、輸出指標與 Evaluation_Report 的位置。
