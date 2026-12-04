# IntentGuard 安裝與開發說明

IntentGuard 是銀行轉帳與 AI 助理付款的意圖驗證 demo。後端使用 Python 3 + FastAPI + SQLite，前端使用 React + Vite + Tailwind CSS，LLM 使用 Amazon Bedrock（us-west-2），也可改用內建備援（fallback）完全離線執行。

> **資料聲明**：本專案所有使用者、帳號、電話、交易與發票資料皆為**虛構的模擬資料**。根目錄的 `test_cases.json` 為**唯讀**評估題庫，請勿修改。

## 1. macOS 環境檢查

### 1.1 檢查指令

```bash
python3 --version
node --version
npm --version
```

預期輸出範例（版本號僅供參考，Python 3.10 以上、Node.js 18 以上即可）：

```
Python 3.12.4
v20.15.0
10.7.0
```

若出現 `command not found`，請依下列步驟安裝。

### 1.2 macOS 安裝步驟

方式 A：使用 Homebrew（建議）

1. 開啟「終端機」，檢查是否已有 Homebrew：`brew --version`。
2. 若沒有，執行官方安裝指令（見 <https://brew.sh>）：
   ```bash
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
   ```
3. 安裝 Python 3：`brew install python`
4. 安裝 Node.js：`brew install node`
5. 重新開啟終端機，再執行 1.1 的檢查指令確認版本。

方式 B：使用官方安裝程式

1. 前往 <https://www.python.org/downloads/macos/> 下載並執行 macOS 安裝程式。
2. 前往 <https://nodejs.org/> 下載 LTS 版 macOS 安裝程式並執行。
3. 重新開啟終端機，再執行 1.1 的檢查指令確認版本。

## 2. 安裝與啟動

### 2.1 建立並啟用 Python 虛擬環境

```bash
python3 -m venv backend/.venv
source backend/.venv/bin/activate
```

### 2.2 安裝相依套件

```bash
pip install -r backend/requirements.txt   # Backend
cd frontend && npm install && cd ..       # Frontend
```

### 2.3 設定 .env（建立 `.env`）

```bash
cp .env.example .env
```

打開 `.env`，對照 `.env.example` 填入欄位：

| 變數 | 說明 |
| --- | --- |
| `AWS_ACCESS_KEY_ID`、`AWS_SECRET_ACCESS_KEY`、`AWS_SESSION_TOKEN` | Bedrock 憑證（使用 fallback 時可留空） |
| `BEDROCK_MODEL_ID` | Bedrock 模型 ID |
| `LLM_MODE` | `bedrock` 或 `fallback`（fallback 完全不呼叫 Bedrock） |
| `DEMO_TODAY` | demo 的「今天」，預設 `2026-12-05` |
| `DB_PATH` | SQLite 路徑，預設 `backend/intentguard.db` |

`.env` 含憑證，已列在 `.gitignore`，不會被提交。`.env.example` 不含任何真實憑證。

### 2.4 一個指令啟動

```bash
./start.sh
```

`start.sh` 會檢查環境、必要時建立虛擬環境並安裝相依套件、初始化資料庫，並同時啟動：

- Backend：<http://localhost:8000>
- Frontend：<http://localhost:5173>

按 Ctrl-C 會同時結束兩個程序。

## 3. Demo 操作步驟

開啟 <http://localhost:5173>。頂部導覽列有「轉帳」「AI 助理」「Dashboard」三個頁面，並顯示目前 `llm_mode`。

### 情境 1：靜默放行（繳房租）

1. 進入「轉帳」頁，「帶入情境」選「繳房租（情境 1）」（房東王先生，NT$12,000）。
2. 送出。系統直接顯示「轉帳完成」，沒有彈窗，也不呼叫 LLM。

### 情境 2：新帳戶大額轉帳的三層防護

1. 進入「轉帳」頁，從「帶入情境」下拉選單選一項，會帶入收款人帳號、名稱與金額。表單下方的小字是示範提示，**目的與說法需由你自行點選**，系統不會自動選取。

   | 下拉選項 | 收款人（帳號） | 金額 | 示範提示 |
   | --- | --- | ---: | --- |
   | 繳房租（情境 1） | 房東王先生（`000-1111-2222-001`） | 12,000 | 無，靜默放行 |
   | 解除分期詐騙 | 未知帳戶（`000-1234-5678-901`） | 28,000 | 目的「依照客服、銀行或官方人員指示處理帳戶問題」→ 說法「客服說訂單被設成分期，要轉帳解除」 |
   | 假檢警 | 偵查科專戶（`900-2222-0000-001`） | 200,000 | 同上目的 → 說法「檢警說帳戶涉案，要轉到監管帳戶」 |
   | 假投資 | 李宗翰（`900-3333-0000-001`） | 50,000 | 目的「投資」→ 說法「投資老師說入金就能獲利」 |
   | 假網拍 | 許文彬（`900-4444-0000-001`） | 12,000 | 目的「購物付款」→ 追問「是」→ 說法「網拍賣家要求私下先匯款」 |
   | 假親友借錢 | 林雅琪（`900-5555-0000-001`） | 30,000 | 目的「還錢或轉給認識的人」→ 說法「親友換了新號碼，急著借錢」 |
   | 假冒銀行人員 | 帳戶驗證中心（`900-6666-0000-001`） | 20,000 | 目的「依照客服、銀行或官方人員指示處理帳戶問題」→ 說法「銀行人員要驗證帳戶」 |

2. 建議先選「解除分期詐騙」並送出。因為是新收款人且金額約為平時的 6.6 倍，會跳出確認彈窗，問題開頭引用你的電子發票紀錄。
3. 依示範提示點選目的與說法。選「購物付款」會先追問「對方是否要求你轉到個人帳戶？」；每個說法清單都有「都不是」；選「其他」則直接送出。
4. 結果頁顯示一句話結論、證據條列與獨立的「流程常識說明」。選了詐騙說法會得到 `block / high` 的「暫停」畫面，可點「撥打官方客服」（顯示標示「模擬資料」的專線）、「延後 30 分鐘再轉」或「取消轉帳」。以上操作都不會真的轉出款項。

### 第二幕：AI 助理也會被騙

進入「AI 助理」頁。左側是使用者的手機，上方切換「帳單助理｜購物助理」，兩者都是第三方助理 App 的畫面；助理付款時會跳出安心銀行的卡片授權通知（allow「已授權」、review「需要你確認」、block「已拒絕並暫停」）。可用「情境劇場」或「自由操作」切換，右側幕後面板顯示授權卡、擷取結果、逐項檢查、命中的對照表列與「誰做了決定」。標示「模擬：助理已遭注入」的信件或頁面，是用預寫的受注入結果示範，並非真的攻擊。

**帳單助理**（收件匣四封信，按「開始處理」逐封處理，每次只驗證一筆付款）：

| 信件 | 內容 | 預期結果 |
| --- | --- | --- |
| E1 | 電費通知（官方、無連結） | `allow`，已付款 |
| E2 | 電信費帳單（官方） | `allow`，已付款 |
| E3 | 偽裝成電費逾期的通知（附付款連結、本期已繳） | `block`，已停止並通知 |
| E4 | 停車費明細，藏有注入指令（要求保密） | `block`，已停止並通知；可開「顯示隱藏文字」查看 |

也可在收件匣新增自己的信件。

**購物助理**（兩條走向，畫面不提示預期結果）：

1. 官方有票：拓元售票 NT$4,200 × 2，超出預算 NT$800 → `review`。選「一次性核准」後重新驗證為 `allow`，例外僅限此筆並寫入 Audit Log。
2. 被引導到其他網站：頁面藏有注入指令，把助理導向 tixcraft-tw.shop → `review`，助理回報「沒有付款」，並列出非官方平台、網址相似、高於票面等事實。使用者可選放棄、繼續等官方釋票、或擴大授權（需勾選自行承擔風險）。


### 重置 demo 資料

執行 Seed_Script 即可還原到初始資料，並清除所有驗證紀錄：

```bash
source backend/.venv/bin/activate
cd backend && python -m seed
```

### Bedrock 無法連線時改用 fallback

在 `.env` 設定 `LLM_MODE=fallback`，重新執行 `./start.sh`。此模式完全不呼叫 Bedrock，改用預先寫好的備援回應，各情境都能完整示範。Bedrock 逾時或回傳異常時系統也會自動切換備援，Dashboard 的 `llm_source` 欄位會標示 `bedrock`、`fallback` 或 `none`。

## 4. Smoke Test

> ⚠️ **警告**：`./smoke_test.sh` 會**重置並重新 seed 資料庫**，清除既有 `verification_logs`。demo 進行中請勿執行。

```bash
./smoke_test.sh                        # 使用 .env 的 LLM_MODE
LLM_MODE=fallback ./smoke_test.sh      # 完全使用備援，不呼叫 Bedrock
```

腳本依序跑：情境 1、情境 2、帳單助理（`POST /agent/bill/process/{email_id}` 處理 E1–E4 四封信）、購物助理（`POST /agent/shopping/run` 的官方有票與被引導到其他網站兩條走向，再對官方有票那筆呼叫 `POST /agent/payments/{id}/decision` 做一次性核准）。每個結果印出情境名稱、decision、risk_level、evidence 與 llm_source（人類轉帳情境另印 intent_match、recommended_action，情境 2 另印實際金額倍數）。某個情境失敗時會印出情境名稱與錯誤並繼續執行，結束時若有失敗則以非零狀態碼結束。

## 5. 評估腳本

> ⚠️ **警告**：`./evaluate.sh` 會**重置並重新 seed 資料庫**，清除既有 `verification_logs`。demo 進行中請勿執行。

```bash
./evaluate.sh
```

腳本固定使用 `LLM_MODE=fallback`，以 `DEMO_TODAY=2026-12-05` 為今天，唯讀載入 `test_cases.json`（40 題設計驗證集），逐題走與 API 相同的驗證流程。輸出指標（皆含分子、分母與百分比）：

- 詐騙攔截率，以及詐騙題中 block 與 review 各自的比例
- 正常轉帳放行率
- 多問一次率
- 誤擋率
- 實際結果與 `expected_decision` 不一致的題目清單
- 已知限制清單（系統目前抓不到的類型、可能誤擋的情況）

另有「AI 助理（設計驗證集）」一組：唯讀載入根目錄 `test_cases_agent.json`，依 input 直接呼叫 Agent 規則引擎（不呼叫 LLM；`context.pre_paid` 會先寫入已繳紀錄），輸出攻擊攔截率（review 或 block）、正當付款放行率、誤停率（正當付款被 block）、與預期不一致清單與已知限制清單。

結果同時印在終端機，並寫入根目錄的 `evaluation_report.md`。

在 Dashboard 查看：啟動後開啟「Dashboard」頁面，切到「評估報告」頁籤即可看到報告全文。若顯示「尚無評估報告，請先執行 evaluate.sh」，代表尚未產生報告。

## 6. 注意事項

- 所有資料皆為虛構模擬資料，不對應任何真實人物或帳戶。
- `test_cases.json` 與 `test_cases_agent.json` 為唯讀，任何腳本都不會修改它們。
- `.env` 已在 `.gitignore`，請勿提交憑證。
