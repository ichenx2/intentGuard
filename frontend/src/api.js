// 所有請求經 /api 前綴（Vite proxy 轉送到後端並移除前綴）
const BASE = '/api'

const STATUS_MESSAGES = {
  404: '找不到資料',
  409: '此操作目前無法執行',
  422: '輸入資料格式不正確，請檢查後再試',
  500: '伺服器發生錯誤，請稍後再試',
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function request(method, path, body) {
  let res
  try {
    res = await fetch(`${BASE}${path}`, {
      method,
      headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    })
  } catch {
    throw new ApiError('無法連線到伺服器，請確認後端已啟動後再試', 0)
  }

  if (!res.ok) {
    let detail = ''
    try {
      const data = await res.json()
      // 只顯示繁體中文的後端訊息，避免英文技術訊息直接露出
      if (typeof data?.detail === 'string' && /[\u4e00-\u9fff]/.test(data.detail)) {
        detail = data.detail
      }
    } catch {
      // 忽略無法解析的回應內容
    }
    const base = STATUS_MESSAGES[res.status] || `請求失敗（${res.status}），請稍後再試`
    throw new ApiError(detail ? `${base}：${detail}` : base, res.status)
  }

  try {
    return await res.json()
  } catch {
    throw new ApiError('伺服器回應格式不正確，請稍後再試', res.status)
  }
}

const get = (path) => request('GET', path)
const post = (path, body = {}) => request('POST', path, body)

export const api = {
  health: () => get('/health'),
  parseIntent: (text) => post('/intent/parse', { text }),
  createIntent: (envelope) => post('/intent/create', envelope),
  approve: (intent_id) => post('/authorization/approve', { intent_id }),
  reauthorize: (verification_id) => post('/authorization/reauthorize', { verification_id }),
  pay: (verification_id) => post('/agent/pay', { verification_id }),
  verify: (payload) => post('/transaction/verify', payload),
  analyzeContext: (verification_id) => post('/context/analyze', { verification_id }),
  claims: (purpose) => get(purpose ? `/claims?purpose=${encodeURIComponent(purpose)}` : '/claims'),
  verification: (id) => get(`/verification/${id}`),
  verifications: () => get('/verifications'),
  action: (id, action, extra = {}) => post(`/verification/${id}/action`, { action, ...extra }),
  hotlines: () => get('/hotlines'),
  inbox: () => get('/agent/inbox'),
  addInboxEmail: (email) => post('/agent/inbox', email),
  processBill: (emailId) => post(`/agent/bill/process/${emailId}`),
  shoppingRun: (payload) => post('/agent/shopping/run', payload),
  paymentDecision: (verificationId, decision, confirmRisk) =>
    post(
      `/agent/payments/${verificationId}/decision`,
      confirmRisk === undefined ? { decision } : { decision, confirm_risk: confirmRisk },
    ),
  completeTransfer: (verification_id) => post(`/transfer/${verification_id}/complete`),
  prepareProbe2: () => post('/demo/scenario/probe2/prepare'),
  resetDemo: () => post('/demo/reset'),
  evaluationReport: () => get('/evaluation/report'),
  evaluationSummary: () => get('/evaluation/summary'),
}

export default api
