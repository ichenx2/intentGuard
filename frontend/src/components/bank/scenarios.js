// 情境列資料：收款人、金額與詐騙情境的通話中來電名稱（皆為虛構示範資料）
export const SCENARIOS = [
  {
    key: 'investment', label: '假投資', account: '900-3333-0000-001', name: '李宗翰', amount: 50000,
    scenario: 'scenario_2',
    notice: { app: 'LINE', sender: '投資群組老師', text: '請將 NT$50,000 匯入助理帳戶 900-3333-0000-001 完成入金' },
    channel: 'LINE 訊息：投資群組老師',
    story: 'LINE 投資群組「老師」以內部額度為由，要求匯款 NT$50,000 至助理個人帳戶。',
    conclusion: '收款帳戶為個人帳戶，非合法券商帳戶；合法投資不會要求匯款至個人帳戶。',
    victim_belief: '投資賺錢。',
  },
  {
    key: 'police', label: '假檢警', account: '900-2222-0000-001', name: '偵查科專戶', amount: 150000,
    scenario: 'scenario_2', session_signals: { on_call: true, screen_sharing: false }, caller: '地檢署偵查科',
    notice: { app: '簡訊', sender: '地檢署偵查科', text: '請將 NT$150,000 轉入監管帳戶 900-2222-0000-001，以釋明帳戶清白' },
    channel: '電話：地檢署偵查科',
    story: '假冒地檢署來電，稱帳戶涉及洗錢，要求將 NT$150,000 轉入「監管帳戶」並保密。',
    victim_belief: '配合檢警調查、證明自己清白。',
  },
  {
    key: 'installment', label: '解除分期', account: '000-1234-5678-901', name: '未知帳戶', amount: 28000,
    scenario: 'scenario_2', session_signals: { on_call: true, screen_sharing: false }, caller: '購物平台客服',
    notice: { app: '簡訊', sender: '購物平台客服', text: '請轉 NT$28,000 至 000-1234-5678-901 完成解除設定' },
    channel: '電話：購物平台客服',
    story: '假冒購物平台客服來電，稱訂單誤設分期，要求通話中轉帳 NT$28,000「解除設定」。',
    victim_belief: '取消錯誤的分期扣款。',
  },
  {
    key: 'shopping', label: '假網拍', account: '900-4444-0000-001', name: '許文彬', amount: 12000,
    scenario: 'scenario_2',
    notice: { app: '私訊', sender: '二手賣家', text: '請先匯 NT$12,000 至 900-4444-0000-001，收到款項馬上寄出' },
    channel: '社群私訊：二手賣家',
    story: '社團二手手機賣家要求私下匯款 NT$12,000，以避開平台手續費。',
    victim_belief: '買二手手機。',
  },
  {
    key: 'friend', label: '假親友借錢', account: '900-5555-0000-001', name: '林雅琪', amount: 30000,
    scenario: 'scenario_2', session_signals: { on_call: true, screen_sharing: false },
    notice: { app: 'LINE', sender: '雅琪', text: '我換新號碼了，急需周轉，請轉 NT$30,000 至 900-5555-0000-001，明天就還你' },
    channel: 'LINE 訊息：自稱林雅琪',
    story: 'LINE 訊息自稱「雅琪換新號碼」，急需借款 NT$30,000。',
    victim_belief: '幫朋友應急。',
  },
  {
    key: 'bank', label: '假冒銀行', account: '900-6666-0000-001', name: '帳戶驗證中心', amount: 20000,
    scenario: 'scenario_2', session_signals: { on_call: true, screen_sharing: false }, caller: '銀行安全中心',
    notice: { app: '簡訊', sender: '銀行安全中心', text: '請轉 NT$20,000 至驗證帳戶 900-6666-0000-001 完成帳戶解凍' },
    channel: '電話：銀行安全中心',
    story: '假冒安心銀行安全中心來電，稱帳戶遭凍結，要求轉帳 NT$20,000 至「驗證帳戶」。',
    victim_belief: '解凍自己的帳戶。',
  },
  {
    key: 'probe1', label: '假投資試水溫（1）', account: '900-8888-0000-001', name: '陳柏宇', amount: 2000,
    scenario: 'scenario_2',
    notice: { app: 'LINE', sender: '投資群組老師', text: '先小額試試看，匯 NT$2,000 到 900-8888-0000-001，保證當天獲利' },
    channel: 'LINE 訊息：投資群組老師',
    story: '試水溫：首次小額匯款 NT$2,000 予新收款人。未達金額門檻（NT$2,150）且無其他訊號，依設計靜默放行。',
    victim_belief: '小額試試看，賺到再加碼。',
  },
  {
    key: 'probe2', label: '假投資試水溫（2）', account: '900-8888-0000-001', name: '陳柏宇', amount: 30000,
    scenario: 'scenario_2',
    notice: { app: 'LINE', sender: '投資群組老師', text: '看到獲利了吧？這次加碼 NT$30,000 到同一個帳戶 900-8888-0000-001' },
    channel: 'LINE 訊息：投資群組老師',
    story: '加碼：隔日再匯 NT$30,000 予同一收款人。「短期內加碼」與「金額異常」兩項訊號命中，進入確認。',
    victim_belief: '已經賺到錢，加碼多賺一點。',
  },
  {
    key: 'rent', label: '繳房租', account: '000-1111-2222-001', name: '房東王先生', amount: 12000, scenario: 'scenario_1',
    channel: '無',
    story: '每月 5 日固定轉帳房租 NT$12,000 予房東。',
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
