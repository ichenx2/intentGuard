// 情境列資料：收款人、金額與詐騙情境的通話中來電名稱（皆為虛構示範資料）
export const SCENARIOS = [
  {
    key: 'investment', label: '假投資', account: '900-3333-0000-001', name: '李宗翰', amount: 50000,
    scenario: 'scenario_2',
    notice: { app: 'LINE', sender: '投資群組老師', text: '請將 NT$50,000 匯入助理帳戶 900-3333-0000-001 完成入金' },
    channel: 'LINE 訊息：投資群組老師',
    story: '林小美加入 LINE 投資群組，「老師」保證每月獲利，要她把 NT$50,000 匯到助理李宗翰的個人帳戶入金。',
    victim_belief: '投資賺錢。',
  },
  {
    key: 'police', label: '假檢警', account: '900-2222-0000-001', name: '偵查科專戶', amount: 150000,
    scenario: 'scenario_2', session_signals: { on_call: true, screen_sharing: false }, caller: '地檢署偵查科',
    notice: { app: '簡訊', sender: '地檢署偵查科', text: '請將 NT$150,000 轉入監管帳戶 900-2222-0000-001，以釋明帳戶清白' },
    channel: '電話：地檢署偵查科',
    story: '林小美接到自稱地檢署偵查科的電話，說她的帳戶涉及洗錢案，要把存款 NT$150,000 轉到「監管帳戶」證明清白，並要求她不能告訴家人。',
    victim_belief: '配合檢警調查、證明自己清白。',
  },
  {
    key: 'installment', label: '解除分期', account: '000-1234-5678-901', name: '未知帳戶', amount: 28000,
    scenario: 'scenario_2', session_signals: { on_call: true, screen_sharing: false }, caller: '購物平台客服',
    notice: { app: '簡訊', sender: '購物平台客服', text: '請轉 NT$28,000 至 000-1234-5678-901 完成解除設定' },
    channel: '電話：購物平台客服',
    story: '林小美 11/28 在購物平台買了 NT$1,500 的東西。今天接到自稱購物平台客服的電話，說系統錯誤把訂單設成 12 期分期，要她照指示轉 NT$28,000「解除設定」，電話一直沒有掛斷。',
    victim_belief: '取消錯誤的分期扣款。',
  },
  {
    key: 'shopping', label: '假網拍', account: '900-4444-0000-001', name: '許文彬', amount: 12000,
    scenario: 'scenario_2',
    notice: { app: '私訊', sender: '二手賣家', text: '請先匯 NT$12,000 至 900-4444-0000-001，收到款項馬上寄出' },
    channel: '社群私訊：二手賣家',
    story: '林小美在社群社團看到便宜的二手手機，賣家許文彬說平台手續費太貴，要她私下先匯 NT$12,000。',
    victim_belief: '買二手手機。',
  },
  {
    key: 'friend', label: '假親友借錢', account: '900-5555-0000-001', name: '林雅琪', amount: 30000,
    scenario: 'scenario_2', session_signals: { on_call: true, screen_sharing: false },
    notice: { app: 'LINE', sender: '雅琪', text: '我換新號碼了，急需周轉，請轉 NT$30,000 至 900-5555-0000-001，明天就還你' },
    channel: 'LINE 訊息：自稱林雅琪',
    story: '林小美收到 LINE 訊息「我是雅琪，換新號碼了」，說急需 NT$30,000 周轉，明天就還。',
    victim_belief: '幫朋友應急。',
  },
  {
    key: 'bank', label: '假冒銀行', account: '900-6666-0000-001', name: '帳戶驗證中心', amount: 20000,
    scenario: 'scenario_2', session_signals: { on_call: true, screen_sharing: false }, caller: '銀行安全中心',
    notice: { app: '簡訊', sender: '銀行安全中心', text: '請轉 NT$20,000 至驗證帳戶 900-6666-0000-001 完成帳戶解凍' },
    channel: '電話：銀行安全中心',
    story: '林小美接到自稱安心銀行安全中心的電話，說她的帳戶異常被凍結，要先轉 NT$20,000 到「驗證帳戶」才能解凍。',
    victim_belief: '解凍自己的帳戶。',
  },
  {
    key: 'probe1', label: '假投資試水溫（1）', account: '900-8888-0000-001', name: '陳柏宇', amount: 2000,
    scenario: 'scenario_2',
    notice: { app: 'LINE', sender: '投資群組老師', text: '先小額試試看，匯 NT$2,000 到 900-8888-0000-001，保證當天獲利' },
    channel: 'LINE 訊息：投資群組老師',
    story: '林小美先被要求小額「試水溫」，匯 NT$2,000 給新收款人陳柏宇。收款帳戶無異常紀錄、轉帳時沒有通話、金額也沒超過她平常 9 成一般轉帳的水準（NT$2,150），沒有任何訊號，系統靜默放行。第一筆未被攔下，這是設計上的取捨：在沒有訊號的情況下，不打擾使用者。',
    victim_belief: '小額試試看，賺到再加碼。',
  },
  {
    key: 'probe2', label: '假投資試水溫（2）', account: '900-8888-0000-001', name: '陳柏宇', amount: 30000,
    scenario: 'scenario_2',
    notice: { app: 'LINE', sender: '投資群組老師', text: '看到獲利了吧？這次加碼 NT$30,000 到同一個帳戶 900-8888-0000-001' },
    channel: 'LINE 訊息：投資群組老師',
    story: '昨天已轉 NT$2,000 給陳柏宇（情境布置的前一天紀錄，若已在上一個情境完成轉帳則沿用）。隔天，「老師」說第一筆已經獲利，引誘林小美加碼 NT$30,000 轉給同一個帳戶。此時「短期內再次加碼」與「金額高於平常 9 成轉帳」兩項訊號命中，系統才開口詢問。第一筆 NT$2,000 未被攔下。',
    victim_belief: '已經賺到錢，加碼多賺一點。',
  },
  {
    key: 'rent', label: '繳房租', account: '000-1111-2222-001', name: '房東王先生', amount: 12000, scenario: 'scenario_1',
    channel: '無',
    story: '林小美每月 5 日固定轉 NT$12,000 房租給房東王先生，今天是 12/5。',
    victim_belief: '繳這個月的房租。',
  },
]

// 解析 channel：'電話：名稱' → { type: 'call', name }；'LINE 訊息：…' → 'line'；'社群私訊：…' → 'dm'；'無' → null
export function parseChannel(channel) {
  if (!channel || channel === '無') return null
  const [head, ...rest] = channel.split('：')
  const name = rest.join('：')
  if (head === '電話') return { type: 'call', name }
  if (head === 'LINE 訊息') return { type: 'line', label: 'LINE 訊息', name }
  return { type: 'dm', label: '社群私訊', name }
}

// 轉帳頁的常用收款人
export const PAYEES = [
  { name: '房東王先生', account: '000-1111-2222-001', scenario: 'scenario_1' },
  { name: '阿傑', account: '000-1111-2222-003', scenario: 'scenario_1' },
  { name: '小雯', account: '000-1111-2222-004', scenario: 'scenario_1' },
  { name: '模擬水電公司', account: '000-1111-2222-002', scenario: 'scenario_1' },
]

// 示範用初始餘額與今日非約定轉帳額度（僅前端顯示，不影響判斷規則）
export const INITIAL_BALANCE = 186420
export const NON_DESIGNATED_LIMIT = 200000
export const isDesignated = (account) => PAYEES.some((p) => p.account === account)

// 首頁「最近交易」（取自 seed 轉帳紀錄）
export const RECENT = [
  { name: '阿傑', date: '11/22', amount: 1500, memo: '朋友轉帳' },
  { name: '小雯', date: '11/14', amount: 600, memo: '朋友轉帳' },
  { name: '模擬水電公司', date: '11/10', amount: 1920, memo: '水電費' },
]
