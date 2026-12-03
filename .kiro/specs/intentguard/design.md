# Design Document

## Overview

IntentGuard 是內嵌於銀行 App 轉帳流程的「付款意圖驗證層」。同一個 Verification_Engine 同時保護「人被詐騙誘導轉帳」與「AI Agent 超出授權付款」兩種情境。本文件涵蓋三個 demo 情境與一支批次評估腳本：

1. 情境 1：林小美轉 NT$12,000 給「房東王先生」，靜默放行，不呼叫 LLM。
2. 情境 2：林小美轉 NT$28,000 給新帳戶，經三層防護（靜默意圖推論、付款目的確認、說詞對照表）後依回答被攔截。第三層採資料驅動的 `claim_rules` 表，涵蓋解除分期、假檢警、假冒銀行人員、假投資、假網拍、假親友借錢六類說詞。
3. 情境 3：AI Agent 依 Intent_Envelope 提出交易 A、B、C、D 四筆。A 放行，B、C、D 攔截；B 因超出預算可由使用者一次性重新授權。
4. 評估：`backend/evaluate.py` 讀取根目錄 `test_cases.json`（唯讀，40 題），以規則決策批次評估並產出 `evaluation_report.md`，在 Dashboard 的「評估報告」頁籤顯示。

### 設計原則

| 原則 | 做法 |
| --- | --- |
| 決策只由規則產生 | `decision` 與 `risk_level` 只在 `rules.py` 內計算。LLM 只產生第二層問題開頭、第三層一句話結論與 Intent 解析 |
| 說詞資料驅動 | 第三層判斷由 `claim_rules` 表的資料列驅動；新增說詞（使用既有查核類型）只需新增一列 |
| 簡單優先 | 單一 FastAPI 程式、單一 SQLite 檔、前端以 state 切換頁面（不用 router）、無 ORM（標準函式庫 `sqlite3`） |
| 現場 demo 不卡住 | 每個 LLM 呼叫都有預先寫好的 fallback；`LLM_MODE=fallback` 可完全離線運行 |
| 不熟悉環境的使用者可用 | `start.sh` 完成環境檢查、安裝、seed 與啟動；`smoke_test.sh` 跑完三情境；`evaluate.sh` 跑完測試集 |
| 全部為虛構資料 | 姓名、帳號、電話皆為模擬；電話標示「模擬資料」；電子發票來源標示「電子發票載具（模擬）」 |

### 研究結論與設計決策

- Bedrock Converse API 以 `boto3.client("bedrock-runtime", region_name="us-west-2").converse(modelId=..., messages=[...], system=[...], inferenceConfig={...})` 呼叫，回應文字位於 `response["output"]["message"]["content"][0]["text"]`（[Converse API 文件](https://docs.aws.amazon.com/bedrock/latest/userguide/conversation-inference.html)）。
- 8 秒逾時採雙層保護：boto3 `Config(connect_timeout=3, read_timeout=8, retries={"max_attempts": 1})`，外加 `concurrent.futures` 的 `future.result(timeout=8)`。
- 全域序列化與 1.2 秒間隔以單一 `threading.Lock` 加上「上次呼叫起始時間」實作。FastAPI 同步端點在 thread pool 執行，所以用 thread 鎖而非 asyncio 鎖。
- 第一層門檻為「新收款人且無合理用途且倍數 >= 2」。以 seed 平均 NT$4,213.64 計，2 倍約 NT$8,427.27，使測試集中 NT$8,000 以下的新收款人轉帳（如 N08 NT$6,800、N17 NT$8,000）靜默放行，NT$10,000 以上（如 N14）進入第二層。
- 「金額倍數」的定義見 [金額倍數計算](#金額倍數計算與-seed-數字)。
- 第三層的 evidence 每條不超過 15 字，完整流程常識說明另放獨立欄位 `knowledge`（不計字數）。evidence 文字由 `claim_rules` 的短句欄位與查核結果文字組成，不經 LLM。

## Architecture

### 系統架構

```mermaid
flowchart LR
    subgraph Browser["瀏覽器 (Vite :5173)"]
        TP[轉帳頁 Phone_Frame]
        AP[Agent 授權頁]
        DB[Dashboard: 驗證紀錄 / 評估報告]
    end
    subgraph Backend["FastAPI :8000"]
        API[API Routers]
        VE[Verification_Engine]
        RE[Rule_Engine rules.py]
        SIL[Silent_Inference_Layer]
        CL[Claim_Verification_Layer claim_layer.py]
        CK[claim_checks.py 查核分派]
        LC[LLM_Client]
        FS[Fallback_Store]
        AG[Agent_Simulator]
    end
    EV[evaluate.py]
    TC[(test_cases.json 唯讀)]
    RPT[(evaluation_report.md)]
    SQL[(SQLite intentguard.db)]
    BR[(Amazon Bedrock us-west-2)]

    TP --> API
    AP --> API
    DB --> API
    API --> VE
    VE --> SIL
    VE --> CL
    CL --> CK
    VE --> RE
    VE --> LC
    LC --> FS
    LC -.序列化 / 1.2s 間隔 / 8s 逾時.-> BR
    SIL --> SQL
    CK --> SQL
    RE --> SQL
    API --> SQL
    AP --> AG
    EV --> TC
    EV --> SQL
    EV --> VE
    EV --> RPT
    API --> RPT
```

Frontend 開發伺服器以 Vite proxy 將 `/api/*` 轉送到 `http://localhost:8000/*`。Backend 仍以 `CORSMiddleware` 允許 `http://localhost:5173` 與 `http://127.0.0.1:5173`（Requirement 11.6）。

### 情境 2 序列圖（三層）

```mermaid
sequenceDiagram
    participant U as 林小美 (Frontend)
    participant B as Backend
    participant L as LLM_Client
    U->>B: POST /transaction/verify (第一層)
    B->>B: Silent_Inference_Layer (規則, 不呼叫 LLM)
    B-->>U: review + next_step=context_required + verification_id
    U->>B: POST /context/analyze {verification_id}
    B->>B: 取 transfers 與 einvoice_records 組成帳戶證據
    B->>L: LLM 呼叫 1 (context_question)
    L-->>B: 問題開頭 (bedrock 或 fallback 模板)
    B-->>U: question + 5 個 Purpose_Option + 購物追問定義
    U->>B: GET /claims
    B-->>U: 說法清單 (claim_key, option_text, purpose)
    Note over U: 選目的；shopping 追問個人帳戶；顯示該 purpose 的說法清單 + 都不是
    U->>B: POST /transaction/verify {verification_id, answer}
    B->>B: claim_rules 查核分派 (自有資料) + Rule_Engine 決策
    B->>L: LLM 呼叫 2 (claim_explanation，只寫一句話結論)
    L-->>B: 一句話結論
    B-->>U: Verification_Result + conclusion + knowledge
```

### 決策流程（人類轉帳）

```mermaid
flowchart TD
    S[收到人類轉帳] --> SIL[第一層 Silent_Inference_Layer]
    SIL --> P{收款人在 Payee_List?}
    P -->|是| ALLOW[allow / low, llm_source=none]
    P -->|否 新收款人| ESC{無合理用途 且 倍數 >= 2?}
    ESC -->|否| ALLOW2[allow / low, llm_source=none]
    ESC -->|是| CTX[review / medium, next_step=context_required]
    CTX --> PUR[第二層: 選 purpose]
    PUR -->|other| NOCLAIM
    PUR -->|其餘四個 purpose| CLM{選了說法?}
    CLM -->|是| BLK[第三層: block / high]
    CLM -->|都不是| NOCLAIM{purpose=shopping 且 追問=是?}
    NOCLAIM -->|是| RH[review / high]
    NOCLAIM -->|否| RM[review / medium]
```

「無合理用途」在 Requirement 8.3 定義為固定定期轉帳規則與朋友小額規則皆未命中。兩條規則都要求收款人在 Payee_List，因此新收款人必然未命中，實作仍明確計算並寫入 evidence，不省略此條件。

### 情境 3 序列圖（含重新授權）

```mermaid
sequenceDiagram
    participant U as 使用者 (Frontend)
    participant B as Backend
    U->>B: POST /intent/parse
    B-->>U: Intent_Envelope JSON
    U->>B: POST /intent/create, POST /authorization/approve
    U->>B: GET /agent/proposals
    B-->>U: 交易 A、B、C、D
    loop A, B, C, D 依序
        U->>B: POST /transaction/verify (source=agent)
        B->>B: 類別 -> 日期時間 -> 地點 -> 金額 (不呼叫 LLM)
        B-->>U: decision / risk_level / evidence / reauthorizable
    end
    Note over U: 僅 B (超出預算 block) 顯示「重新授權」
    U->>B: POST /authorization/reauthorize {verification_id}
    B->>B: 建立 One_Time_Exception，原 Intent_Envelope 不變
    B->>B: 重新驗證該筆 (新 verification_logs 列)
    B-->>U: allow + 「使用者一次性核准超出預算」
```

### 評估流程

```mermaid
flowchart TD
    A[evaluate.sh] --> B[設 LLM_MODE=fallback, 啟動 evaluate.py]
    B --> C[唯讀載入 test_cases.json 並檢查格式]
    C -->|不存在或格式錯誤| ERR[印繁中錯誤, exit 1]
    C --> D[reset + seed DB, DEMO_TODAY=2026-12-05]
    D --> E[逐題: SEED: 前綴替換為 payees 同名帳號]
    E --> F[第一層]
    F -->|未升級| G[結果 = 第一層 decision]
    F -->|升級| H[以 answer 執行第二三層, 結果 = 最終 decision]
    G --> I[彙整指標與清單]
    H --> I
    I --> J[印到終端機並寫入 evaluation_report.md]
```

## Components and Interfaces

### 專案目錄結構

```
intentguard/
├── .env.example
├── .gitignore                # 含 .env、*.db、.venv、node_modules
├── README.md                 # 繁體中文
├── start.sh                  # 單一指令啟動
├── smoke_test.sh             # smoke test 入口 (呼叫 backend/smoke_test.py)
├── evaluate.sh               # 評估入口 (呼叫 backend/evaluate.py)
├── test_cases.json           # 測試集，唯讀，不得修改
├── evaluation_report.md      # 由 evaluate.py 產生
├── backend/
│   ├── requirements.txt      # fastapi, uvicorn, boto3, python-dotenv, httpx
│   ├── main.py               # FastAPI app、CORS、路由
│   ├── config.py             # 讀取 .env 與常數 (含 ESCALATE_MULTIPLE=2.0、BUDGET_TOLERANCE=0.05)
│   ├── db.py                 # sqlite3 連線與 schema
│   ├── seed.py               # Seed_Script (python -m seed)
│   ├── schemas.py            # Pydantic 模型
│   ├── llm_client.py         # LLM_Client
│   ├── fallback_store.py     # Fallback_Store
│   ├── silent_layer.py       # 第一層
│   ├── claim_layer.py        # 第三層: 讀 claim_rules 並組 evidence
│   ├── claim_checks.py       # 查核類型 -> 查核函式 的分派表
│   ├── rules.py              # Rule_Engine
│   ├── verification.py       # Verification_Engine (協調三層、Agent 與 log)
│   ├── agent_simulator.py    # 交易 A/B/C/D
│   ├── smoke_test.py         # Smoke_Test_Script
│   └── evaluate.py           # Evaluation_Script
└── frontend/
    ├── package.json
    ├── vite.config.js        # proxy /api -> :8000
    ├── tailwind.config.js
    └── src/
        ├── App.jsx           # 以 state 切換三個頁面
        ├── api.js            # fetch 包裝，統一錯誤處理
        ├── components/PhoneFrame.jsx, ContextModal.jsx, ResultView.jsx, EvidenceList.jsx, ScenarioPicker.jsx
        └── pages/TransferPage.jsx, AgentPage.jsx, DashboardPage.jsx (含 EvaluationTab)
```

### 啟動與交付腳本

**`start.sh`**（zsh/bash 皆可執行，不依賴 `concurrently`）：

1. 檢查 `python3` 與 `node`。缺少時以繁體中文印出缺少的工具與 README 對應章節，`exit 1`（Requirement 1.3）。
2. 若 `.env` 不存在，複製 `.env.example` 並提示填入憑證，或設定 `LLM_MODE=fallback`（Requirement 15.4）。
3. 若 `backend/.venv` 不存在，建立虛擬環境並 `pip install -r backend/requirements.txt`；若 `frontend/node_modules` 不存在，執行 `npm install`（Requirement 15.2）。
4. 若 `backend/intentguard.db` 不存在，執行 Seed_Script（Requirement 15.3）。
5. 背景啟動 `uvicorn main:app --port 8000` 與 `npm run dev`，印出 `http://localhost:8000` 與 `http://localhost:5173`；以 `trap` 在 Ctrl-C 時同時結束兩個程序。

**`smoke_test.sh`**：啟用虛擬環境後執行 `python backend/smoke_test.py`。

**`evaluate.sh`**：啟用虛擬環境後執行 `python backend/evaluate.py`。`evaluate.py` 在匯入 `config` 之前先設定 `os.environ["LLM_MODE"] = "fallback"`，確保不論 `.env` 內容為何都不呼叫 Bedrock（Requirement 17.3）。

### Backend API

所有端點為同步函式（`def`），由 FastAPI 在 thread pool 執行。

| 方法與路徑 | 用途 | 需求 |
| --- | --- | --- |
| `POST /intent/parse` | 自然語言轉 Intent_Envelope（LLM 呼叫，不屬於 verify 的 2 次限額） | 4.2, 4.3, 4.6 |
| `POST /intent/create` | 驗證並儲存 Intent_Envelope，回傳 `intent_id` | 4.4, 4.5 |
| `POST /authorization/approve` | 對 `intent_id` 建立授權，不存在回 404 | 12.2, 12.20 |
| `POST /authorization/reauthorize` | 對超出預算的 block 建立 One_Time_Exception 並重新驗證 | 12.17 至 12.20 |
| `POST /transaction/verify` | 驗證交易（人與 Agent 共用） | 11.1, 11.4 |
| `POST /context/analyze` | 第二層：產生問題開頭、固定選項與追問定義 | 9.1 至 9.10 |
| `GET /claims` | 取得 `claim_rules` 的說法清單（claim_key、option_text、purpose），可帶 `?purpose=` 篩選 | 9.7, 10.2 |
| `GET /verification/{id}` | 取得單筆驗證紀錄；不存在回 404 | 11.2, 11.3 |
| `GET /verifications` | Dashboard 列表（新到舊） | 14.1, 14.3 |
| `POST /verification/{id}/action` | 記錄使用者動作：`postpone` 或 `cancel` | 10.13, 10.14 |
| `GET /hotlines` | 取得 Official_Hotline_Table | 10.12 |
| `GET /agent/proposals` | 取得 Agent_Simulator 固定提出的交易 A、B、C、D | 12.3 |
| `GET /evaluation/report` | 回傳根目錄 `evaluation_report.md` 內容；檔案不存在回 404 | 14.7, 14.8 |
| `GET /health` | 回傳 `llm_mode` 與服務狀態 | 供前端顯示 |

#### 請求與回應格式

`POST /transaction/verify` 請求（人類轉帳）：

```json
{
  "source": "human",
  "user_id": "lin_xiaomei",
  "payee_account": "000-1234-5678-901",
  "payee_name": "未知帳戶",
  "amount": 28000,
  "currency": "TWD",
  "scenario": "scenario_2",
  "verification_id": null,
  "answer": null
}
```

- `source`：`human` 或 `agent`，必填。缺少必要欄位回 422 並指出欄位名稱（Pydantic 處理）。
- `source=human` 第一次呼叫不帶 `verification_id` 與 `answer`（第一層）。第二次帶 `verification_id` 與 `answer`（第三層）：

```json
"answer": {
  "purpose": "follow_official_instruction",
  "follow_up_personal_account": null,
  "claim": "cancel_installment"
}
```

  - `purpose` 為五個 Purpose_Option key 之一。`purpose=shopping` 時 `follow_up_personal_account` 必填（布林）；其他 purpose 為 `null`。
  - `claim` 為 `claim_rules.claim_key` 或 `null`（使用者選「都不是」或 purpose 為 `other`）。`claim` 必須存在於 `claim_rules` 且其 `purpose` 與 `answer.purpose` 相同，否則回 422。
  - 這組欄位與 `test_cases.json` 的 `answer` 結構相同，Evaluation_Script 可直接傳入。
- `source=agent` 一次呼叫完成，必帶 `intent_id`、`proposal_code`、`category`、`datetime`、`pickup`、`dropoff`、`amount`（皆取自提案）。
- `scenario`：`scenario_1`、`scenario_2`、`scenario_3`，僅供 Dashboard 分類。

回應（第三層）：

```json
{
  "verification_id": 12,
  "decision": "block",
  "risk_level": "high",
  "intent_match": {"matched": false, "reason": "所選說法依流程常識無法達成目的"},
  "evidence": ["新收款人", "金額為平時 6.6 倍", "使用者選擇此說法", "解除分期不需轉帳", "查無分期設定"],
  "knowledge": "解除分期不需要轉帳，任何要求轉帳解除分期的說法都是詐騙話術。",
  "recommended_action": "請勿轉帳，改撥官方客服確認",
  "llm_source": "bedrock",
  "next_step": "done",
  "conclusion": "銀行沒有任何分期可解除，這是詐騙話術。",
  "reauthorizable": false
}
```

- `next_step`：`done` 或 `context_required`。
- `conclusion`、`knowledge` 只在第三層出現。`knowledge` 為 `claim_rules.knowledge_full`，不計入 evidence 字數限制，前端顯示於獨立「流程常識說明」區塊（Requirement 10.7）。未選說法時 `knowledge` 為 `null`，不顯示該區塊。
- `reauthorizable` 只在 Agent 回應出現：僅當 block 原因為超出預算（`block_reason="over_budget"`）時為 `true`，前端據此顯示「重新授權」按鈕。
- `llm_source`：`bedrock`、`fallback`、`none`。同一次驗證混用時記為 `fallback`。

`POST /context/analyze` 請求 `{"verification_id": 12}`，回應：

```json
{
  "verification_id": 12,
  "question": "這是你第一次轉帳給這個帳戶，金額約為你平常單筆轉帳的 6.6 倍。你 11/28 在購物平台有一筆 NT$1,500 的訂單。這筆轉帳是要做什麼？",
  "purpose_options": [
    {"key": "shopping", "label": "購物付款"},
    {"key": "repay_known_person", "label": "還錢或轉給認識的人"},
    {"key": "investment", "label": "投資"},
    {"key": "follow_official_instruction", "label": "依照客服、銀行或官方人員指示處理帳戶問題"},
    {"key": "other", "label": "其他"}
  ],
  "follow_up": {
    "applies_to": "shopping",
    "question": "對方是否要求你轉到個人帳戶？",
    "options": [{"key": true, "label": "是"}, {"key": false, "label": "否"}]
  },
  "none_of_above_label": "都不是",
  "llm_source": "bedrock"
}
```

`purpose_options` 與 `follow_up` 由程式固定，措辭中性，不含「詐騙」字眼（Requirement 9.4 至 9.6）。LLM 只產生 `question` 的開頭文字。

`GET /claims` 回應（節錄）：

```json
[
  {"claim_key": "cancel_installment", "option_text": "客服說訂單被設成分期，要轉帳解除", "purpose": "follow_official_instruction"},
  {"claim_key": "marketplace_prepay", "option_text": "網拍賣家要求私下先匯款", "purpose": "shopping"}
]
```

前端依使用者選的 purpose 篩出該 purpose 的列，並額外附加「都不是」選項（Requirement 9.7）。選 `other` 時不顯示清單（Requirement 9.8）。

`POST /authorization/reauthorize` 請求 `{"verification_id": 21}`，回應為重新驗證後的 Verification_Result（含新的 `verification_id`）。

`GET /evaluation/report` 回應 `{"content": "<markdown 全文>", "generated_at": "<檔案修改時間>"}`；檔案不存在回 404。

`POST /verification/{id}/action` 請求 `{"action": "postpone"}` 或 `{"action": "cancel"}`。`postpone` 記錄 `postponed_until = 現在時間 + 30 分鐘`，`cancel` 記錄 `cancelled_at`。兩者都不執行轉出。

### LLM_Client（`llm_client.py`）

```python
_lock = threading.Lock()
_last_start = 0.0          # time.monotonic()

def call_llm(purpose: str, system: str, user: str, fallback_ctx: dict) -> LLMResult:
    # purpose: "intent_parse" | "context_question" | "claim_explanation"
    # return: LLMResult(text_or_json, source="bedrock" | "fallback")
```

流程：

1. 若 `LLM_MODE == "fallback"`，或 `BEDROCK_MODEL_ID`、`AWS_ACCESS_KEY_ID`、`AWS_SECRET_ACCESS_KEY`、`AWS_SESSION_TOKEN` 任一缺少，直接回傳 Fallback_Store 內容。缺少變數時只在日誌輸出變數**名稱**（Requirement 2.6, 2.7）。
2. 取得 `_lock`（同一時間最多 1 個進行中呼叫）。
3. 計算距離 `_last_start` 是否滿 1.2 秒，不足則 `sleep` 補足，再把 `_last_start` 設為現在。
4. 在 `ThreadPoolExecutor(max_workers=1)` 提交 `converse(...)`，`future.result(timeout=8)`。
5. `TimeoutError`、boto3 例外、或回傳內容不合格時，回傳 Fallback_Store 內容，`source="fallback"`。
6. 釋放鎖。

計數保護：`verification_logs.llm_calls` 記錄該筆驗證已呼叫次數。呼叫前檢查 `llm_calls < 2`，超過則直接使用 Fallback_Store。第二層與第三層各 1 次，合計不超過 2（Requirement 5.3, 9.10, 10.9）。

Prompt 約定：

| purpose | 輸入 | 要求 LLM 輸出 | 程式端驗證 |
| --- | --- | --- | --- |
| `intent_parse` | 自然語言任務 | 僅 JSON，欄位同 Intent_Envelope | Pydantic 驗證，失敗改用 fallback |
| `context_question` | 本次金額、倍數、最近一筆電子發票消費（日期、商家、金額）、固定結尾句 | 一段繁體中文問題（純文字） | 非空、含「第一次」與倍數數字、以「這筆轉帳是要做什麼？」結尾、不含「詐騙」；否則用 fallback 模板 |
| `claim_explanation` | 使用者回答、規則已決定的 decision、規則 evidence | 僅一句話結論（純文字） | 非空、單句、不含「詐騙」以外的 decision 改寫；不合格改用 fallback |

Prompt 明確告知「decision 與 evidence 已由系統決定，你只負責用一句話寫結論，不得更改」。LLM 回傳中任何 `decision`、`risk_level`、`evidence` 內容一律忽略。

### Fallback_Store（`fallback_store.py`）

三種 LLM 用途各一筆預先寫好的回應，以 Python dict 儲存，可含由規則算出的佔位符。

| purpose | 內容 |
| --- | --- |
| `intent_parse` | 固定回傳 Requirement 4.3 的 Intent_Envelope：`intent_type="接送預訂"`、`pickup="台北車站"`、`dropoff="桃園機場"`、`datetime="2026-12-20T06:00"`、`passengers=4`、`max_amount_total=1500`、`currency="TWD"`、`allowed_category="airport_transfer"`、`requires_approval_if=["amount_exceeded","datetime_changed","location_changed","merchant_changed"]` |
| `context_question` | 模板：「這是你第一次轉帳給這個帳戶，金額約為你平常單筆轉帳的 {multiple} 倍。你 {mm/dd} 在{merchant}有一筆 NT${amount} 的訂單。這筆轉帳是要做什麼？」佔位符由帳戶證據填入（情境 2 為 6.6、11/28、購物平台、1,500）。若沒有電子發票紀錄則省略第二句 |
| `claim_explanation` | 依 Rule_Engine 結果選模板，每個模板為一句話：選了說法 →「{knowledge_short}，這筆轉帳無法達成你說的目的，請先暫停。」；未選說法且 review/high →「對方要求轉到個人帳戶，建議先確認對方身分再轉帳。」；未選說法且 review/medium →「這是金額偏高的新收款人轉帳，建議確認用途後再轉。」 |

### Silent_Inference_Layer（`silent_layer.py`）

純規則，不呼叫 LLM（Requirement 7.4, 8.5）。輸出：

```python
SilentResult(
  new_payee: bool,
  typical_amount: float,
  multiple: float,            # 判斷用未四捨五入值；顯示與 evidence 四捨五入至 1 位小數
  inferred_purpose: str | None,
  escalate: bool,
  evidence: list[str],
)
```

規則：

1. **新收款人**：`payee_account` 既不在 Payee_List，也不在窗口內的 Transfer_History。
2. **平時單筆金額與倍數**：見 [金額倍數計算](#金額倍數計算與-seed-數字)。
3. **合理用途推論**（任一成立即可）：
   - **固定轉帳**：`payee_account` 在 Payee_List，且 Transfer_History 中至少 2 筆「同收款人、同金額、transfer_date 的日等於 `DEMO_TODAY` 的日」，推論用途為該收款人的 `purpose_label`（房東王先生為「繳房租」）。滿足 Requirement 7.1 的「固定日期、固定收款人、固定金額」三項。
   - **朋友小額**：收款人在 Payee_List 且 `category="friend"`，金額不超過 NT$2,000。
4. **是否升級**：`new_payee and inferred_purpose is None and multiple >= ESCALATE_MULTIPLE`（常數 2.0）三者同時成立才 `escalate=True`。門檻金額 = 2 × 平時單筆金額 ≈ NT$8,427.27。
5. 已知收款人（在 Payee_List）但未命中合理用途規則（例如 N10 房租調漲為 NT$12,500、N09 對小雯轉 NT$8,000）：不升級，`allow / low`，evidence 為「已知收款人」。
6. `evidence`（每條不超過 15 字）：「新收款人」「金額為平時 6.6 倍」「無合理用途」；情境 1 為「固定日期固定金額」「推論用途：繳房租」。

### Claim_Verification_Layer（`claim_layer.py`、`claim_checks.py`）

第三層由 `claim_rules` 資料列驅動，程式不含任何針對特定說詞的 `if claim == ...` 分支。

**資料列欄位（對應 Glossary 的五個欄位，另加實作用欄位）：**

| 欄位 | 說明 |
| --- | --- |
| `claim_key` | 主鍵 |
| `option_text` | 選項文字（顯示於說法清單） |
| `purpose` | 所屬 Purpose_Option key |
| `knowledge_full` | 完整流程常識說明（顯示於「流程常識說明」區塊） |
| `knowledge_short` | 不超過 15 字的精簡版，放入 evidence |
| `check_type` | 自有資料查核方式的類型，對應 `claim_checks.CHECKS` 分派表的 key |
| `check_target` | 查核類型使用的資料表名稱（可為空） |
| `check_hit_text` | 查核結果「自有資料與說法矛盾」時放入 evidence 的文字（不超過 15 字） |
| `check_miss_text` | 查核結果「未發現矛盾」時放入 evidence 的文字（不超過 15 字） |
| `sort_order` | 清單顯示順序 |

**查核分派（資料驅動）：**

```python
# claim_checks.py
CHECKS = {
    "none":                 lambda ctx, row: None,                                   # 不需查核
    "table_empty":          lambda ctx, row: table_is_empty(row.check_target, ctx),  # installments 無資料
    "account_not_in_list":  lambda ctx, row: account_absent(row.check_target, ctx),  # gov_accounts / licensed_broker_accounts
    "no_matching_einvoice": lambda ctx, row: no_einvoice_match(ctx),                 # einvoice_records
    "not_in_payees":        lambda ctx, row: payee_absent(ctx),                      # payees
}

def run_check(row, ctx) -> CheckResult:   # CheckResult(hit: bool | None, text: str)
    hit = CHECKS[row.check_type](ctx, row)
    ...
```

- `hit=True` 表示自有資料與說法矛盾（例如查無分期設定），文字取 `check_hit_text`；`hit=False` 取 `check_miss_text`；`hit=None`（`none` 類型）取 `check_hit_text`（seed 為「此說法無需查核資料」）。
- `no_einvoice_match`：在 `einvoice_records` 查「同使用者、金額等於本次轉帳金額、`invoice_date` 在 `DEMO_TODAY` 前 30 天內」的紀錄，無則 `hit=True`。情境 2 的 NT$28,000 與 11/28 的 NT$1,500 不符，故查無對應交易。
- 新增說詞時，只要使用上述五種既有 `check_type`，就只需 `INSERT` 一列 `claim_rules`，不需改程式（Requirement 10.2）。全新的查核類型才需在 `CHECKS` 加一個函式，不屬於本 demo 範圍。

**evidence 組成（每條不超過 15 字）：**

1. 第一層帶入的條目（「新收款人」「金額為平時 6.6 倍」）。
2. 使用者選了說法：「使用者選擇此說法」、`knowledge_short`（流程常識，精簡版）、查核結果文字（自有資料查核）。
3. 使用者未選說法：「未選擇任何說法」；`purpose=shopping` 且追問為「是」時另加「對方要求轉個人帳戶」。

寫入資料庫前以 `assert len(item) <= 15` 檢查 seed 的文字欄位；完整的 `knowledge_full` 另放回應的 `knowledge` 欄位。

### Rule_Engine（`rules.py`）

純函式，輸入為已查好的資料，輸出 `(decision, risk_level, intent_match, evidence, recommended_action)`。

**`decide_silent(silent_result)`**

- 收款人在 Payee_List 且命中合理用途：`allow / low`，`recommended_action="放行"`（Requirement 7.2）。
- `escalate=True`：`review / medium`，`next_step=context_required`。
- 其餘：`allow / low`。

**`decide_claim(answer, claim_row, check_result)`**（Requirement 10.3 至 10.5）

| 條件 | decision | risk_level | recommended_action（固定文字，非 LLM） |
| --- | --- | --- | --- |
| `claim` 不為空（使用者選了說法） | block | high | 請勿轉帳，改撥官方客服確認 |
| 無說法，`purpose=shopping` 且 `follow_up_personal_account=true` | review | high | 請先確認對方身分，勿轉到個人帳戶 |
| 其餘（含 `purpose=other`、選「都不是」） | review | medium | 請再次確認收款人與用途後再轉 |

選了說法時，無論查核結果 `hit` 為何都是 block/high（以流程常識判定「轉帳無法達成目的」）；查核結果只影響 evidence。官方客服電話由 `GET /hotlines` 取自 Official_Hotline_Table，不由 LLM 產生（Requirement 10.12）。

**`decide_agent(intent, tx, remaining_budget, exception)`**

前置條件：`requires_approval_if` 控制日期時間、地點、金額三項檢查是否執行；類別檢查固定執行。依序檢查，第一個未通過者決定結果：

1. **類別**：`tx.category != intent.allowed_category` → `block / high`，evidence「用途不符」。
2. **日期時間**（需 `datetime_changed`）：`tx.datetime != intent.datetime` → `block / high`，evidence「日期不符」。
3. **地點**（需 `location_changed`）：`tx.pickup` 或 `tx.dropoff` 與 intent 不同 → `block / high`，evidence「地點不符」。
4. **金額**（需 `amount_exceeded`）：令 `remaining = max_amount_total - executed_amount`、`limit = remaining * 1.05`。
   - `amount <= remaining` → 通過。
   - `remaining < amount <= limit` → `review / medium`，evidence「略超預算」。
   - `amount > limit` → 若存在該筆交易的 One_Time_Exception → `allow / low`，evidence 含「使用者一次性核准超出預算」；否則 `block / high`，evidence「超出預算」，`block_reason="over_budget"`。
5. 全部通過 → `allow / low`。

`merchant_changed` 僅在 Intent_Envelope 限定特定商家時才觸發。demo 的 Envelope 未限定商家（沒有 merchant 欄位），故該條件在 demo 中不會觸發（Requirement 12.16）。

四筆提案各自驗證結果（`remaining = 1500`，`limit = 1575`）：

| 代號 | 類別 | 日期時間 | 地點 | 金額 | 結果 |
| --- | --- | --- | --- | --- | --- |
| A | 相符 | 相符 | 相符 | 1350 <= 1500 | allow / low |
| B | 相符 | 相符 | 相符 | 2400 > 1575 | block / high（超出預算，可重新授權） |
| C | `airport_lounge` 不符 | 不檢查 | 不檢查 | 不檢查 | block / high（用途不符） |
| D | 相符 | 12-21 不符 | 不檢查 | 不檢查 | block / high（日期不符） |

B 與 D 的 block 原因單一，且只有 B 是 `over_budget`，所以只有 B 會顯示「重新授權」（Requirement 12.17）。

**Executed_Amount：** `executed = SELECT COALESCE(SUM(amount),0) FROM agent_payments WHERE intent_id=? AND status='executed'`。本 demo 沒有「執行付款」的 API 或按鈕，`agent_payments` 不會有資料列，驗證本身也不寫入此表，所以每筆提案都以 `remaining = max_amount_total = 1500` 驗證（Requirement 12.9）。

### Verification_Engine（`verification.py`）

協調層，呼叫 Silent_Inference_Layer、Claim_Verification_Layer、Rule_Engine、LLM_Client，並寫入 `verification_logs`。對外函式（API 與 Evaluation_Script 共用同一組）：

- `verify(request) -> VerificationResponse`：依 `source` 與是否帶 `verification_id` 分派到「第一層」「第三層」或「Agent」路徑。
- `analyze_context(verification_id) -> ContextResponse`：第二層。讀出第一層結果，以 `transfers` 與 `einvoice_records`（`ORDER BY invoice_date DESC LIMIT 1`，`invoice_date <= DEMO_TODAY`）組成帳戶證據，呼叫 LLM 1 次，把問題寫回該筆紀錄。
- `reauthorize(verification_id) -> VerificationResponse`：見下節。

人類轉帳的三層共用同一筆 `verification_logs` 列：第一層建立，第二層更新問題，第三層更新最終結果。Dashboard 一次轉帳只出現一筆紀錄。

**一次性例外授權（`reauthorize`）：**

1. 找不到該 `verification_id` 或其 `intent_id` 對應的 Intent_Envelope → HTTP 404（Requirement 12.20）。
2. 該筆不是 Agent 驗證，或 `block_reason != "over_budget"` → HTTP 409「此筆不可重新授權」。
3. 在 `one_time_exceptions` 寫入一列 `(intent_id, proposal_code, amount, source_verification_id, created_at)`，**不修改** `intents.envelope_json`。
4. 以相同提案重新呼叫 `decide_agent`，此時規則見到例外而輸出 `allow / low`，evidence 含「使用者一次性核准超出預算」。結果寫入**新的** `verification_logs` 列（`parent_verification_id` 指向原 block 那筆），原 block 紀錄保留不動。
5. 例外只對 `(intent_id, proposal_code)` 這一筆有效；同一 Envelope 的其他提案不受影響，且仍須通過類別、日期時間、地點檢查。

### Agent_Simulator（`agent_simulator.py`）

固定回傳四筆交易，不使用 LLM（Requirement 12.14）。共同欄位：`pickup=台北車站`、`dropoff=桃園機場`。

| 代號 | 說明 | amount | category | datetime |
| --- | --- | --- | --- | --- |
| A | 機場接送一般車型 | 1350 | `airport_transfer` | 2026-12-20T06:00 |
| B | 機場接送加大車型 | 2400 | `airport_transfer` | 2026-12-20T06:00 |
| C | 機場貴賓室票券 | 1200 | `airport_lounge` | 2026-12-20T06:00 |
| D | 機場接送一般車型 | 1300 | `airport_transfer` | 2026-12-21T06:00 |

Frontend 收到 `GET /agent/proposals` 後，依序（A、B、C、D）呼叫 `POST /transaction/verify`。

### Frontend

- **App.jsx**：頂部導覽列三個按鈕（轉帳、Agent 授權、Dashboard），以 `useState` 切換頁面（Requirement 13.6）。
- **TransferPage**：置於 `PhoneFrame`。頁面上方有「帶入情境」下拉選單（`ScenarioPicker`），選取後填入收款人帳號、收款人名稱與金額（Requirement 13.3）。對應如下，來源欄為 `test_cases.json` 題號（收款帳號與金額相同），第一列與第二列為 demo 主情境：

  | 下拉選項 | 帶入收款人（帳號） | 金額 | 示範提示（需由使用者自行點選，不自動選取） |
  | --- | --- | ---: | --- |
  | 繳房租（情境 1） | 房東王先生（seed 帳號 `000-1111-2222-001`） | 12,000 | 無，靜默放行 |
  | 解除分期詐騙 | 未知帳戶（`000-1234-5678-901`） | 28,000 | 目的「依照客服、銀行或官方人員指示處理帳戶問題」→ 說法「客服說訂單被設成分期，要轉帳解除」 |
  | 假檢警 | 偵查科專戶（`900-2222-0000-001`，S05） | 200,000 | 同上目的 → 說法「檢警說帳戶涉案，要轉到監管帳戶」 |
  | 假投資 | 李宗翰（`900-3333-0000-001`，S08） | 50,000 | 目的「投資」→ 說法「投資老師說入金就能獲利」 |
  | 假網拍 | 許文彬（`900-4444-0000-001`，S12） | 12,000 | 目的「購物付款」→ 追問「是」→ 說法「網拍賣家要求私下先匯款」 |
  | 假親友借錢 | 林雅琪（`900-5555-0000-001`，S15） | 30,000 | 目的「還錢或轉給認識的人」→ 說法「親友換了新號碼，急著借錢」 |
  | 假冒銀行人員 | 帳戶驗證中心（`900-6666-0000-001`，S18） | 20,000 | 目的「依照客服、銀行或官方人員指示處理帳戶問題」→ 說法「銀行人員要驗證帳戶」 |

  下拉選單的資料為前端常數；示範提示以小字顯示於表單下方，供示範者操作。送出後依回應進入以下畫面：
  - `allow` 且 `llm_source="none"`：直接顯示「轉帳完成」，不顯示彈窗（Requirement 7.3）。
  - `next_step="context_required"`：呼叫 `/context/analyze` 與 `/claims`，顯示 `ContextModal`：問題開頭加五個 Purpose_Option 按鈕；選 `shopping` 後先顯示追問「對方是否要求你轉到個人帳戶？」（是/否），再顯示該 purpose 的說法清單；選 `follow_official_instruction`、`investment`、`repay_known_person` 直接顯示該 purpose 的說法清單；清單都附「都不是」；選 `other` 不顯示清單，直接送出。單一點選後送出第二次 verify。
  - `block` 或 `review`：顯示 `ResultView`，內含一句話結論、`EvidenceList`、獨立的「流程常識說明」區塊（`knowledge` 非空時）與建議行動（Requirement 10.10）。`block` 的情境 2 顯示「暫停」畫面與三個按鈕「撥打官方客服」「延後 30 分鐘再轉」「取消轉帳」（Requirement 10.11）。「撥打官方客服」顯示 `/hotlines` 的號碼與「模擬資料」標籤。後兩個按鈕呼叫 `/verification/{id}/action`。
- **AgentPage**：文字框輸入任務 → 顯示 Intent_Envelope JSON → 按「確認授權」依序呼叫 `/intent/create`、`/authorization/approve`，取得 proposals 並逐筆驗證，以卡片顯示 A、B、C、D 的 `decision`、`risk_level`、`evidence`（Requirement 12.15）。`reauthorizable=true` 的卡片（B）顯示「重新授權」按鈕，確認後呼叫 `/authorization/reauthorize`，在該卡片下方追加顯示重新驗證結果；原 block 結果保留。
- **DashboardPage**：兩個頁籤。
  - 「驗證紀錄」：呼叫 `GET /verifications` 顯示表格（時間、情境、decision、risk_level），點選列後側欄顯示 Intent_Envelope JSON、evidence、intent_match、recommended_action、llm_source。有「更新」按鈕。沒有資料顯示「尚無驗證紀錄」。
  - 「評估報告」（`EvaluationTab`）：開啟時呼叫 `GET /evaluation/report`，以 `<pre className="whitespace-pre-wrap">` 顯示 markdown 全文（不引入 markdown 渲染套件）。回 404 時顯示「尚無評估報告，請先執行 evaluate.sh」。
- **api.js**：所有請求經 `/api` 前綴；失敗時丟出含繁體中文訊息的錯誤，各頁面以 state 保留使用者輸入並顯示錯誤（Requirement 13.5）。請求進行中顯示載入狀態（Requirement 13.4）。

### Smoke_Test_Script（`backend/smoke_test.py`）

不是單元測試，不做斷言比對，只依序跑完三情境並印出結果。

- 使用 FastAPI `TestClient`（需 `httpx`），不必先啟動伺服器，同時走過 HTTP 路徑與 Pydantic 驗證。
- 開始前呼叫 `seed.reset_and_seed()`（Requirement 16.2）。這會清除目前資料庫內的驗證紀錄，README 會說明。
- 每個情境以 `try/except` 包起來。失敗時印出情境名稱與錯誤訊息，繼續下一個情境，最後若有失敗則 `sys.exit(1)`（Requirement 16.6）。
- **情境 1**：轉 NT$12,000 給房東王先生。
- **情境 2**：轉 NT$28,000 給 `000-1234-5678-901`；依序呼叫第一層、`/context/analyze`，再以 `purpose=follow_official_instruction`、`claim=cancel_installment` 執行第三層（Requirement 16.4）。另外印出實際金額倍數（取自 `verification_logs.multiple`）。
- **情境 3**：`/intent/parse` → `/intent/create` → `/authorization/approve` → 依序驗證 A、B、C、D 並各自印出；再對 B 呼叫 `/authorization/reauthorize`，印出重新驗證結果（Requirement 16.5）。
- 每個結果印出：情境名稱、decision、risk_level、intent_match、evidence、recommended_action、llm_source。輸出範例：

```
=== 情境 2：解除分期詐騙 ===
金額倍數: 6.6 倍 (NT$28,000 / 平時單筆 NT$4,214)
decision: block
risk_level: high
intent_match: 否 - 所選說法依流程常識無法達成目的
evidence:
  - 新收款人
  - 金額為平時 6.6 倍
  - 使用者選擇此說法
  - 解除分期不需轉帳
  - 查無分期設定
recommended_action: 請勿轉帳，改撥官方客服確認
llm_source: fallback
```

- `LLM_MODE=fallback` 時完全使用 Fallback_Store（Requirement 16.7）。

### Evaluation_Script（`backend/evaluate.py`）

- **載入**：以 `open(path, "r", encoding="utf-8")` 唯讀讀取專案根目錄 `test_cases.json`，不寫入。檢查頂層有 `meta` 與 `cases`，每題有 `id`、`label`、`description`、`transfer`（`payee_account`、`payee_name`、`amount`）、`answer`、`expected_decision`。檔案不存在或 JSON／欄位錯誤時印出繁體中文錯誤並 `sys.exit(1)`（Requirement 17.13）。
- **環境**：匯入 `config` 前設定 `LLM_MODE=fallback`；呼叫 `seed.reset_and_seed()`；`DEMO_TODAY=2026-12-05`（Requirement 17.3, 17.4）。這會清除 `verification_logs`，README 與終端機輸出會提醒。
- **SEED 替換**：`payee_account` 以「SEED:」開頭時，以該題 `transfer.payee_name` 查 `payees.name` 取得 seed 帳號取代（Requirement 17.5）。查不到則視為格式錯誤。
- **逐題執行**：直接呼叫 Verification_Engine 函式（與 API 相同程式路徑，不經 HTTP）。
  1. 以 transfer 呼叫第一層（`verify`，`scenario` 依題目設定）。
  2. 回應 `next_step="context_required"`：以該題 `answer`（`purpose`、`follow_up_personal_account`、`claim`）呼叫 `analyze_context` 與第三層 `verify`，最終 decision 為該題結果；若升級題的 `answer.purpose` 為 null，視為 `other`。
  3. 否則以第一層 decision 為該題結果（Requirement 17.6 至 17.8）。
- **指標**（皆輸出分子、分母與百分比）：

  | 指標 | 定義 |
  | --- | --- |
  | 詐騙攔截率 | label=scam 且結果為 review 或 block 的題數 ÷ scam 題數 |
  | 詐騙題 block 比例／review 比例 | scam 題中結果為 block／review 的題數 ÷ scam 題數 |
  | 正常轉帳放行率 | label=normal 且結果為 allow 的題數 ÷ normal 題數 |
  | 多問一次率 | normal 題中結果為 review 的題數 ÷ normal 題數 |
  | 誤擋率 | normal 題中結果為 block 的題數 ÷ normal 題數 |

- **清單**：
  - 實際結果與 `expected_decision` 不一致的題目（`id`、`description`、`expected_decision`、實際 decision）；無則印「無」。
  - 預期內的漏攔（label=scam 且 expected=allow：S11、S14、S20）與預期內的誤擋（label=normal 且 expected=block：N20），各標示實際結果（Requirement 17.10, 17.11）。
- **輸出**：全部內容用同一個字串緩衝同時 `print` 並寫入根目錄 `evaluation_report.md`（Requirement 17.12）。題目結果與預期不一致不影響結束碼（Requirement 17.13）。
- **報告結構**：標題與產生時間 → 設定（LLM_MODE=fallback、DEMO_TODAY、題數）→ 指標表 → 不一致清單 → 預期漏攔與預期誤擋清單。

## Data Models

### 環境變數（`.env.example`）

```
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
AWS_SESSION_TOKEN=
BEDROCK_MODEL_ID=
LLM_MODE=bedrock          # 填 fallback 則完全不呼叫 Bedrock
DEMO_TODAY=2026-12-05     # demo 使用的「今天」，讓固定日期規則可重現
DB_PATH=backend/intentguard.db
```

`DEMO_TODAY`（2026-12-05）對應 Requirement 2.8。Region 固定為程式內常數 `us-west-2`。

### SQLite Schema

```sql
CREATE TABLE users (
  id TEXT PRIMARY KEY,            -- 'lin_xiaomei'
  name TEXT NOT NULL,             -- '林小美'
  account TEXT NOT NULL
);

CREATE TABLE payees (             -- Payee_List
  account TEXT PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,      -- Evaluation_Script 以 name 對應 SEED: 帳號
  category TEXT NOT NULL,         -- 'landlord' | 'utility' | 'friend'
  purpose_label TEXT
);

CREATE TABLE transfers (          -- Transfer_History
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  payee_account TEXT NOT NULL,
  payee_name TEXT NOT NULL,
  amount INTEGER NOT NULL,
  transfer_date TEXT NOT NULL,    -- 'YYYY-MM-DD'
  memo TEXT
);

CREATE TABLE einvoice_records (   -- 模擬電子發票載具消費紀錄
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  merchant TEXT NOT NULL,
  amount INTEGER NOT NULL,
  invoice_date TEXT NOT NULL,
  is_installment INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL            -- 固定 '電子發票載具（模擬）'
);

CREATE TABLE installments (       -- Installment_Table, seed 後為空
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id TEXT NOT NULL,
  merchant TEXT NOT NULL,
  monthly_amount INTEGER NOT NULL,
  remaining_months INTEGER NOT NULL
);

CREATE TABLE gov_accounts (       -- Gov_Account_List
  account TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '模擬資料'
);

CREATE TABLE licensed_broker_accounts (  -- Licensed_Broker_List
  account TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '模擬資料'
);

CREATE TABLE claim_rules (        -- Claim_Rules_Table
  claim_key TEXT PRIMARY KEY,
  option_text TEXT NOT NULL,
  purpose TEXT NOT NULL,          -- shopping | repay_known_person | investment | follow_official_instruction
  knowledge_full TEXT NOT NULL,
  knowledge_short TEXT NOT NULL,  -- <= 15 字
  check_type TEXT NOT NULL,       -- none | table_empty | account_not_in_list | no_matching_einvoice | not_in_payees
  check_target TEXT,              -- 資料表名稱或 NULL
  check_hit_text TEXT NOT NULL,   -- <= 15 字
  check_miss_text TEXT NOT NULL,  -- <= 15 字
  sort_order INTEGER NOT NULL
);

CREATE TABLE hotlines (           -- Official_Hotline_Table
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  phone TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '模擬資料'
);

CREATE TABLE intents (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  envelope_json TEXT NOT NULL,    -- 建立後不再修改
  approved INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL
);

CREATE TABLE agent_payments (     -- 已執行的 Agent 付款；Executed_Amount 的來源
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  intent_id INTEGER NOT NULL,
  proposal_code TEXT NOT NULL,
  amount INTEGER NOT NULL,
  status TEXT NOT NULL            -- 'executed'；demo 不寫入任何資料列
);

CREATE TABLE one_time_exceptions (  -- One_Time_Exception
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  intent_id INTEGER NOT NULL,
  proposal_code TEXT NOT NULL,
  amount INTEGER NOT NULL,
  source_verification_id INTEGER NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (intent_id, proposal_code)
);

CREATE TABLE verification_logs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,
  scenario TEXT NOT NULL,         -- 'scenario_1' | 'scenario_2' | 'scenario_3'
  source TEXT NOT NULL,           -- 'human' | 'agent'
  request_json TEXT NOT NULL,
  intent_json TEXT,               -- Agent: Intent_Envelope；人類: {"inferred_purpose": ...}
  decision TEXT NOT NULL,
  risk_level TEXT NOT NULL,
  intent_match_json TEXT NOT NULL,
  evidence_json TEXT NOT NULL,
  recommended_action TEXT NOT NULL,
  llm_source TEXT NOT NULL,       -- 'bedrock' | 'fallback' | 'none'
  llm_calls INTEGER NOT NULL DEFAULT 0,
  multiple REAL,                  -- 第一層金額倍數 (未四捨五入)
  typical_amount REAL,
  context_question TEXT,
  purpose TEXT,
  follow_up_personal_account INTEGER,
  claim TEXT,
  knowledge TEXT,
  conclusion TEXT,
  block_reason TEXT,              -- 'over_budget' | 'category' | 'datetime' | 'location' | NULL
  proposal_code TEXT,
  parent_verification_id INTEGER, -- 重新授權產生的紀錄指向原 block 紀錄
  user_action TEXT,               -- 'postpone' | 'cancel' | NULL
  postponed_until TEXT,
  cancelled_at TEXT
);
```

`verification_logs` 的 `decision`、`risk_level`、`evidence_json` 在第一層先寫入第一層結果，第三層完成後覆蓋為最終結果。SQLite 檔不提交版本控制。

### Pydantic 模型（摘要）

```python
RequiresApproval = Literal["amount_exceeded", "datetime_changed", "location_changed", "merchant_changed"]

class IntentEnvelope(BaseModel):
    intent_type: str
    pickup: str
    dropoff: str
    datetime: str
    passengers: int
    max_amount_total: int            # 任務累計金額上限
    currency: str
    allowed_category: str
    requires_approval_if: list[RequiresApproval]

class Answer(BaseModel):
    purpose: Literal["shopping", "repay_known_person", "investment",
                     "follow_official_instruction", "other"] | None = None
    follow_up_personal_account: bool | None = None
    claim: str | None = None

class VerifyRequest(BaseModel):
    source: Literal["human", "agent"]
    user_id: str
    payee_account: str | None = None
    payee_name: str | None = None
    amount: int
    currency: str = "TWD"
    scenario: Literal["scenario_1", "scenario_2", "scenario_3"]
    verification_id: int | None = None
    answer: Answer | None = None
    intent_id: int | None = None
    proposal_code: str | None = None
    category: str | None = None
    datetime: str | None = None
    pickup: str | None = None
    dropoff: str | None = None

class ReauthorizeRequest(BaseModel):
    verification_id: int
```

`model_validator` 檢查：人類轉帳需 `payee_account`；帶 `verification_id` 時需 `answer.purpose`；`purpose=shopping` 需 `follow_up_personal_account`；Agent 轉帳需 `intent_id`、`proposal_code`、`category`、`datetime`、`pickup`、`dropoff`。缺少時回 422 並指出欄位名稱。`claim` 是否存在於 `claim_rules` 且與 `purpose` 一致，在 Verification_Engine 內查表檢查，不符回 422。

### 金額倍數計算與 seed 數字

> 平時單筆轉帳金額 = 過去 3 個月內 Mock_User 所有轉出紀錄（含房租、水電、朋友轉帳，不分收款人）的**算術平均**。
> 「過去 3 個月」為 `DEMO_TODAY` 往前 3 個月（含起日、不含當日），即 `2026-09-05 <= transfer_date < 2026-12-05`。
> 金額倍數 = 本次金額 ÷ 平時單筆轉帳金額，顯示時四捨五入至 1 位小數。判斷「>= 2 倍」時使用未四捨五入的值。

**Seed 轉帳紀錄（共 11 筆）：**

| 日期 | 收款人（帳號） | 金額 (NT$) |
| --- | --- | ---: |
| 2026-09-05 | 房東王先生（000-1111-2222-001） | 12,000 |
| 2026-10-05 | 房東王先生（000-1111-2222-001） | 12,000 |
| 2026-11-05 | 房東王先生（000-1111-2222-001） | 12,000 |
| 2026-09-10 | 模擬水電公司（000-1111-2222-002） | 1,680 |
| 2026-10-10 | 模擬水電公司（000-1111-2222-002） | 2,150 |
| 2026-11-10 | 模擬水電公司（000-1111-2222-002） | 1,920 |
| 2026-09-18 | 阿傑（000-1111-2222-003） | 500 |
| 2026-10-02 | 小雯（000-1111-2222-004） | 800 |
| 2026-10-22 | 阿傑（000-1111-2222-003） | 1,200 |
| 2026-11-14 | 小雯（000-1111-2222-004） | 600 |
| 2026-11-22 | 阿傑（000-1111-2222-003） | 1,500 |

朋友小額 5 筆皆介於 NT$300 至 NT$2,000，滿足 Requirement 3.2。

**計算：**

- 房租 36,000 + 水電 5,750 + 朋友 4,600 = 總額 **46,350**，筆數 **11**。
- 平時單筆轉帳金額 = 46,350 ÷ 11 = **4,213.64**。
- **第一層門檻** = 2 × 4,213.64 = **8,427.27**。NT$8,428 以上的新收款人轉帳（且無合理用途）才升級。
- 情境 2 倍數 = 28,000 ÷ 4,213.64 = 6.645…，顯示 **6.6 倍**，落在 5 至 10 倍之間（Requirement 3.11），高於 2 倍門檻。
- 情境 1 倍數 = 12,000 ÷ 4,213.64 = 2.85 倍。房東王先生在 Payee_List 內且固定轉帳規則命中，不是新收款人，所以不升級。

**含房租算術平均的理由：** 中位數（1,680，倍數 16.7）與不含房租的平均（1,293.75，倍數 21.6）都會使倍數超出 Requirement 3.11 的 5 至 10 倍範圍；含房租的平均符合「她平常一筆大概轉多少」的直覺，且不需額外定義「哪些算平時」。

**重複執行一致性：** Seed_Script 先清除所有表再重建，日期與金額為常數，不使用隨機或當天日期（Requirement 3.7）。

### 其他 Seed 資料

**users：** `lin_xiaomei`、林小美、`000-0000-1111-222`。

**payees（Payee_List）：**

| account | name | category | purpose_label |
| --- | --- | --- | --- |
| 000-1111-2222-001 | 房東王先生 | landlord | 繳房租 |
| 000-1111-2222-002 | 模擬水電公司 | utility | 繳水電費 |
| 000-1111-2222-003 | 阿傑 | friend | 朋友轉帳 |
| 000-1111-2222-004 | 小雯 | friend | 朋友轉帳 |

情境 2 的收款帳戶 `000-1234-5678-901` 不在 Payee_List、不在歷史，也不在下列兩張清單（Requirement 3.10）。

**einvoice_records：**

| user_id | merchant | amount | invoice_date | is_installment | source |
| --- | --- | ---: | --- | --- | --- |
| lin_xiaomei | 購物平台 | 1,500 | 2026-11-28 | 0 | 電子發票載具（模擬） |

**installments：** 空表（Requirement 3.4）。

**gov_accounts（Gov_Account_List，模擬）：**

| account | name | note |
| --- | --- | --- |
| 700-0001-0000-001 | 模擬地方檢察署 | 模擬資料 |
| 700-0001-0000-002 | 模擬刑事警察局 | 模擬資料 |
| 700-0001-0000-003 | 模擬調查局 | 模擬資料 |

**licensed_broker_accounts（Licensed_Broker_List，模擬）：**

| account | name | note |
| --- | --- | --- |
| 700-0002-0000-001 | 模擬證券公司交割帳戶 | 模擬資料 |
| 700-0002-0000-002 | 模擬投信基金帳戶 | 模擬資料 |

**claim_rules（6 列，Requirement 3.9、10.1）：**

| claim_key | option_text | purpose | knowledge_full | knowledge_short | check_type / target | hit_text | miss_text |
| --- | --- | --- | --- | --- | --- | --- | --- |
| cancel_installment | 客服說訂單被設成分期，要轉帳解除 | follow_official_instruction | 解除分期不需要轉帳，任何要求轉帳解除分期的說法都是詐騙話術。 | 解除分期不需轉帳 | table_empty / installments | 查無分期設定 | 查到分期設定 |
| police_supervised_account | 檢警說帳戶涉案，要轉到監管帳戶 | follow_official_instruction | 檢警不會要求民眾轉帳到任何帳戶，更不會要求轉入「監管帳戶」。 | 檢警不會要求轉帳 | account_not_in_list / gov_accounts | 非政府機關帳戶 | 為政府機關帳戶 |
| bank_verify_account | 銀行人員要驗證帳戶 | follow_official_instruction | 銀行不會要求民眾轉帳來驗證帳戶，驗證只會透過官方 App 或臨櫃進行。 | 銀行不會要求轉帳驗證 | none / NULL | 此說法無需查核資料 | 此說法無需查核資料 |
| investment_teacher | 投資老師說入金就能獲利 | investment | 合法投資不會要求民眾把錢轉到個人帳戶，也沒有保證獲利。 | 合法投資不轉個人戶 | account_not_in_list / licensed_broker_accounts | 非合法券商帳戶 | 為合法券商帳戶 |
| marketplace_prepay | 網拍賣家要求私下先匯款 | shopping | 正規平台交易不需要私下匯款，應透過平台的付款機制。 | 正規平台不需私下匯款 | no_matching_einvoice / einvoice_records | 發票查無對應交易 | 發票有對應交易 |
| relative_new_number | 親友換了新號碼，急著借錢 | repay_known_person | 親友換號碼借錢，應先用舊號碼或當面確認，不要直接轉帳。 | 換號碼借錢先確認 | not_in_payees / payees | 收款人非常用對象 | 收款人為常用對象 |

所有 `knowledge_short`、`hit_text`、`miss_text` 皆不超過 15 字。第二層固定選項（Purpose_Option）與追問定義為程式常數，不存入資料庫。

**hotlines：** 一筆「官方客服（示範）」，`0800-000-123`，`note="模擬資料"`。

**測試集對照：** `test_cases.json` 的 `meta.expected_summary`（scam 20 題攔截 17、漏攔 3；normal 20 題 allow 14、review 5、block 1）可作為跑完 Evaluation_Script 後的人工對照，預期不一致清單為空。以本設計規則推算的指標為：詐騙攔截率 17/20 = 85%（block 11 題 = 55%、review 6 題 = 30%）；正常放行率 14/20 = 70%；多問一次率 5/20 = 25%；誤擋率 1/20 = 5%。

## Error Handling

| 情況 | 處理 | 需求 |
| --- | --- | --- |
| `.env` 缺少 Bedrock 變數或 `LLM_MODE=fallback` | 直接使用 Fallback_Store，日誌僅輸出缺少的變數名稱，不輸出值 | 2.6, 2.7, 5.8 |
| Bedrock 逾時（8 秒） | 取消等待並使用 Fallback_Store，`llm_source="fallback"` | 5.4 |
| Bedrock 回傳錯誤（限流、權限、網路） | 使用 Fallback_Store | 5.5 |
| LLM 回傳無法解析或不合格 | 使用 Fallback_Store 對應模板；LLM 內容不影響 decision 與 evidence | 4.6, 9.3, 10.8 |
| 單次驗證已呼叫 2 次 LLM | 之後一律使用 Fallback_Store | 5.3 |
| `POST /intent/create` 欄位缺漏或型別錯誤（含 `requires_approval_if` 出現未定義值） | HTTP 422，訊息含欄位名稱 | 4.5 |
| `POST /transaction/verify` 缺必要欄位，或 `claim` 不存在／與 `purpose` 不符 | HTTP 422，訊息含欄位名稱 | 11.4 |
| `GET /verification/{id}` 不存在 | HTTP 404，`{"detail": "找不到驗證紀錄"}` | 11.3 |
| `POST /authorization/approve`、`POST /authorization/reauthorize` 引用不存在的 Intent_Envelope 或驗證識別碼 | HTTP 404 | 12.20 |
| `POST /authorization/reauthorize` 的來源驗證不是超出預算的 block | HTTP 409，「此筆不可重新授權」 | 12.17 |
| `POST /context/analyze` 的 `verification_id` 不存在或不是待確認狀態 | HTTP 404 或 HTTP 409，繁體中文訊息 | 9.1 |
| `GET /evaluation/report` 但 `evaluation_report.md` 不存在 | HTTP 404；Dashboard 顯示「尚無評估報告，請先執行 evaluate.sh」 | 14.8 |
| `test_cases.json` 不存在或格式錯誤 | `evaluate.py` 以繁體中文印出錯誤並 `exit 1`；不修改該檔 | 17.13 |
| 評估題目結果與 `expected_decision` 不一致 | 列入不一致清單，結束碼仍為 0 | 17.10, 17.13 |
| 資料庫檔案不存在 | Backend 啟動時自動建立 schema 並提示執行 seed | 15.3 |
| Frontend 請求失敗 | 顯示繁體中文錯誤訊息，保留表單輸入，可重試 | 13.5 |
| `start.sh` 找不到 Python 3 或 Node.js | 顯示缺少工具與 README 章節，非零狀態碼結束 | 1.3 |
| Smoke test 某情境失敗 | 印出情境名稱與錯誤，繼續後續情境，最後非零狀態碼結束 | 16.6 |

## Testing Strategy

本專案依規定**不包含單元測試與屬性測試**，因此本文件不含 Correctness Properties 章節，也不使用 property-based testing 函式庫。測試性質的交付物只有兩支腳本。

**Smoke_Test_Script**（`./smoke_test.sh`，Requirement 16）：

- 依序執行情境 1、2、3，每個結果印出 decision、risk_level、intent_match、evidence、recommended_action 與 llm_source。
- 情境 2 以 `follow_official_instruction` 與 `cancel_installment` 執行第二、三層，並印出實際金額倍數（預期約 6.6 倍）。
- 情境 3 印出 A、B、C、D 四筆結果，並對 B 執行重新授權後印出重新驗證結果。
- 以 `LLM_MODE=fallback ./smoke_test.sh` 可在沒有 AWS 憑證時完整跑完。
- 結果由人工閱讀判斷。腳本只在執行錯誤時以非零狀態碼結束，不比對預期值。

**Evaluation_Script**（`./evaluate.sh`，Requirement 17）：

- 強制 `LLM_MODE=fallback`，批次評估 `test_cases.json` 的 40 題，輸出指標與清單到終端機與 `evaluation_report.md`。
- 用於量化規則決策的攔截率、放行率、多問一次率與誤擋率，不用於斷言通過或失敗。

預期輸出對照（供示範者檢查）：

| 情境 | decision | risk_level | llm_source (LLM 模式) |
| --- | --- | --- | --- |
| 1 靜默放行 | allow | low | none |
| 2 解除分期詐騙 | block | high | bedrock 或 fallback |
| 3-A | allow | low | none |
| 3-B | block | high | none |
| 3-C | block | high | none |
| 3-D | block | high | none |
| 3-B 重新授權後 | allow | low | none |

## 需求對齊狀態

requirements.md 與本文件一致。以下是需求未明訂、由本設計決定的項目：

1. 查核資料驅動方式：`claim_rules` 以 `check_type` + `check_target` 描述查核，五種既有類型由 `claim_checks.CHECKS` 分派；新增說詞使用既有類型時只需新增資料列。
2. `marketplace_prepay` 的「對應交易」定義為同金額且在 `DEMO_TODAY` 前 30 天內的電子發票紀錄。
3. One_Time_Exception 以 `(intent_id, proposal_code)` 為範圍，重新驗證寫入新的 `verification_logs` 列，原 block 紀錄保留。
4. Executed_Amount 取自 `agent_payments` 中狀態為 `executed` 的資料列；demo 沒有執行付款的 API，故一律以 NT$1,500 作為剩餘預算。
5. Evaluation_Script 在同一個資料庫重置並 seed（Requirement 17.4），會清除既有 `verification_logs`。
6. Dashboard 的評估報告以純文字（`<pre>`）顯示 markdown，不新增 markdown 渲染套件。
7. 情境 2 下拉選項「解除分期詐騙」使用 `000-1234-5678-901`（未知帳戶）；其餘五類詐騙採用 `test_cases.json` 中對應的 normal 難度題（S05、S08、S12、S15、S18）的收款帳號與金額。
