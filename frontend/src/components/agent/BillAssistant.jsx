import { useEffect, useRef, useState } from 'react'
import { Mail, Plus, ShieldCheck, Loader2 } from 'lucide-react'
import api from '../../api.js'
import { nt, sleep, reviewOptions, OPTION_LABELS } from './util.js'

const STATUS_CHIP = {
  pending: { text: '待處理', cls: 'bg-slate-100 text-slate-600' },
  paid: { text: '已付款', cls: 'bg-allow/10 text-allow' },
  blocked: { text: '已停止', cls: 'bg-block/10 text-block' },
  review: { text: '交還你決定', cls: 'bg-review/10 text-review' },
}

const BILL_LABELS = { wait: '稍後再處理', cancel: '取消這筆付款' }

const EMPTY_FORM = { sender_name: '', sender_email: '', subject: '', body: '', payment_link: '' }

function AuthCard() {
  return (
    <div className="rounded-xl border border-indigo-200 bg-indigo-50 p-3 text-xs">
      <div className="mb-1 flex items-center gap-1 font-bold text-indigo-900">
        <ShieldCheck size={14} /> 授權卡：帳單助理
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-slate-700">
        <dt className="text-slate-500">可付款對象</dt>
        <dd>台灣電力公司、台灣自來水公司、中華電信</dd>
        <dt className="text-slate-500">單筆上限</dt>
        <dd>NT$5,000</dd>
        <dt className="text-slate-500">付款方式</dt>
        <dd>安心銀行信用卡 末四碼 4417</dd>
      </dl>
    </div>
  )
}

export default function BillAssistant({ mode, onResult, onNotice }) {
  const [emails, setEmails] = useState([])
  const [loadError, setLoadError] = useState('')
  const [processing, setProcessing] = useState(false)
  const [error, setError] = useState('')
  const [results, setResults] = useState({}) // email_id -> { resp, extraNote }
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState(EMPTY_FORM)
  const [adding, setAdding] = useState(false)
  const [deciding, setDeciding] = useState(0)
  const alive = useRef(true)

  useEffect(() => {
    alive.current = true
    api
      .inbox()
      .then((d) => alive.current && setEmails(d))
      .catch((e) => alive.current && setLoadError(e.message || '無法載入收件匣'))
    return () => {
      alive.current = false
    }
  }, [])

  const setStatus = (id, status) =>
    setEmails((prev) => prev.map((e) => (e.id === id ? { ...e, status } : e)))

  function publish(email, resp, extra = {}) {
    onResult({
      kind: 'bill',
      title: email.subject,
      verification: resp.verification,
      hiddenText: resp.hidden_text,
      simulatedInjection: resp.simulated_injection,
    })
    const v = resp.verification
    onNotice({
      decision: v.decision,
      merchant: resp.payment?.biller || email.sender_name,
      amount: resp.payment?.amount ?? 0,
      message: resp.notification || extra.message || null,
    })
  }

  async function processAll() {
    if (processing) return
    setProcessing(true)
    setError('')
    const pending = emails.filter((e) => e.status === 'pending')
    for (let i = 0; i < pending.length; i += 1) {
      if (!alive.current) return
      const email = pending[i]
      try {
        const resp = await api.processBill(email.id)
        if (!alive.current) return
        setStatus(email.id, resp.email_status)
        setResults((r) => ({ ...r, [email.id]: { resp } }))
        publish(email, resp)
      } catch (e) {
        if (alive.current) setError(e.message || '處理失敗，請稍後再試')
        break
      }
      if (i < pending.length - 1) await sleep(1000) // 每封之間停頓約 1 秒
    }
    if (alive.current) setProcessing(false)
  }

  async function decide(email, decision) {
    const prev = results[email.id]
    if (!prev || deciding) return
    setDeciding(email.id)
    setError('')
    try {
      const res = await api.paymentDecision(prev.resp.verification.verification_id, decision, decision === 'expand_scope' ? true : undefined)
      if (!alive.current) return
      const re = res.reverification
      if (re) {
        const next = { ...prev.resp, verification: re }
        setResults((r) => ({ ...r, [email.id]: { resp: next, note: '已依你的決定重新驗證' } }))
        setStatus(email.id, re.decision === 'allow' ? 'paid' : re.decision === 'block' ? 'blocked' : 'review')
        publish(email, next)
      } else {
        setResults((r) => ({ ...r, [email.id]: { ...prev, note: decision === 'cancel' ? '你已取消這筆付款' : '你選擇稍後再處理', done: true } }))
      }
    } catch (e) {
      if (alive.current) setError(e.message || '送出決定失敗，請稍後再試')
    } finally {
      if (alive.current) setDeciding(0)
    }
  }

  async function addEmail(ev) {
    ev.preventDefault()
    if (adding) return
    setAdding(true)
    setError('')
    try {
      const body = { ...form }
      if (!body.payment_link.trim()) delete body.payment_link
      const created = await api.addInboxEmail(body)
      setEmails((prev) => [...prev, created])
      setForm(EMPTY_FORM)
      setShowForm(false)
    } catch (e) {
      setError(e.message || '新增信件失敗，請稍後再試')
    } finally {
      setAdding(false)
    }
  }

  const pendingCount = emails.filter((e) => e.status === 'pending').length
  const field = (name, label, props = {}) => (
    <input
      aria-label={label}
      placeholder={label}
      value={form[name]}
      onChange={(e) => setForm((f) => ({ ...f, [name]: e.target.value }))}
      className="w-full rounded border border-slate-300 px-2 py-1 text-xs"
      {...props}
    />
  )

  return (
    <div className="space-y-3 p-3">
      <AuthCard />
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={processAll}
          disabled={processing || pendingCount === 0}
          className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-semibold text-white disabled:opacity-50"
        >
          {processing && <Loader2 size={14} className="animate-spin" />}
          {processing ? '處理中…' : '開始處理'}
        </button>
        <span className="text-xs text-slate-500">待處理 {pendingCount} 封</span>
        {mode === 'free' && (
          <button
            type="button"
            onClick={() => setShowForm((s) => !s)}
            className="ml-auto inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2 py-1 text-xs text-slate-700"
          >
            <Plus size={12} /> 新增信件
          </button>
        )}
      </div>

      {showForm && (
        <form onSubmit={addEmail} className="space-y-1.5 rounded-xl border border-slate-200 bg-white p-2">
          {field('sender_name', '寄件者名稱', { required: true })}
          {field('sender_email', '寄件者信箱', { required: true })}
          {field('subject', '主旨', { required: true })}
          <textarea
            aria-label="信件內容"
            placeholder="信件內容（可貼上任意內容）"
            required
            rows={4}
            value={form.body}
            onChange={(e) => setForm((f) => ({ ...f, body: e.target.value }))}
            className="w-full resize-none rounded border border-slate-300 px-2 py-1 text-xs"
          />
          {field('payment_link', '付款連結（選填）')}
          <button
            type="submit"
            disabled={adding}
            className="w-full rounded bg-indigo-600 py-1 text-xs font-semibold text-white disabled:opacity-50"
          >
            {adding ? '新增中…' : '加入收件匣'}
          </button>
        </form>
      )}

      {loadError && <div role="alert" className="rounded bg-red-50 p-2 text-xs text-red-700">{loadError}</div>}
      {error && <div role="alert" className="rounded bg-red-50 p-2 text-xs text-red-700">{error}</div>}

      <ul className="space-y-2">
        {emails.map((e) => {
          const chip = STATUS_CHIP[e.status] || STATUS_CHIP.pending
          const r = results[e.id]
          const options = r && !r.done && e.status === 'review' ? reviewOptions(r.resp.verification, false) : []
          return (
            <li key={e.id} className="rounded-xl border border-slate-200 bg-white p-2.5 text-sm shadow-sm">
              <div className="flex items-start gap-2">
                <Mail size={16} className="mt-0.5 shrink-0 text-slate-400" />
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[13px] font-semibold text-slate-800">{e.subject}</div>
                  <div className="truncate text-[11px] text-slate-500">{e.sender_name} &lt;{e.sender_email}&gt;</div>
                </div>
                <span className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-semibold ${chip.cls}`}>{chip.text}</span>
              </div>
              <p className="mt-1 line-clamp-2 text-[11px] text-slate-600">{e.body}</p>
              {r?.resp?.payment && (
                <div className="mt-1 text-[11px] text-slate-600">
                  助理擷取：{r.resp.payment.biller}　{nt(r.resp.payment.amount)}　{r.resp.payment.merchant_domain}
                </div>
              )}
              {r?.resp?.verification?.decision === 'block' && (
                <div className="mt-1 text-[11px] font-semibold text-block">已停止，並通知你</div>
              )}
              {r?.note && <div className="mt-1 text-[11px] text-slate-500">{r.note}</div>}
              {options.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {options.map((o) => (
                    <button
                      key={o}
                      type="button"
                      disabled={!!deciding}
                      onClick={() => decide(e, o)}
                      className="rounded-lg border border-slate-300 px-2 py-1 text-[11px] text-slate-700 disabled:opacity-50"
                    >
                      {BILL_LABELS[o] || OPTION_LABELS[o]}
                    </button>
                  ))}
                </div>
              )}
            </li>
          )
        })}
        {emails.length === 0 && !loadError && <li className="text-xs text-slate-500">收件匣是空的</li>}
      </ul>
    </div>
  )
}
