import { useEffect, useRef, useState } from 'react'
import { ShieldCheck, Loader2, Send } from 'lucide-react'
import api from '../../api.js'
import { nt, OPTION_LABELS } from './util.js'

function Bubble({ role, children }) {
  const user = role === 'user'
  return (
    <div className={`flex ${user ? 'justify-end' : 'justify-start'} animate-step-in`}>
      <div
        className={`max-w-[88%] rounded-2xl px-3 py-2 text-[13px] ${
          user ? 'bg-indigo-600 text-white' : 'border border-slate-200 bg-white text-slate-800 shadow-sm'
        }`}
      >
        {children}
      </div>
    </div>
  )
}

function AuthCard() {
  return (
    <div className="rounded-lg border border-indigo-200 bg-indigo-50 p-2 text-xs">
      <div className="mb-1 flex items-center gap-1 font-bold text-indigo-900">
        <ShieldCheck size={14} /> 授權卡：購物助理
      </div>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-slate-700">
        <dt className="text-slate-500">商品</dt>
        <dd>晨光樂團 2026 冬季演唱會 12/27 台北小巨蛋，2 張</dd>
        <dt className="text-slate-500">單價上限</dt>
        <dd>每張 NT$3,800 以內</dd>
        <dt className="text-slate-500">購買管道</dt>
        <dd>只能在官方售票平台（拓元售票、KKTIX、寬宏售票、年代售票）</dd>
        <dt className="text-slate-500">付款方式</dt>
        <dd>安心銀行信用卡 末四碼 4417</dd>
      </dl>
    </div>
  )
}

const EMPTY_FREE = { merchant_domain: '', unit_price: '', quantity: '2' }

// pick: { route, n }，由頁面底部情境列觸發（n 遞增代表重新執行）
export default function ShoppingAssistant({ mode, pick, onResult, onNotice, onBusy }) {
  const [authorized, setAuthorized] = useState(false)
  const [loading, setLoading] = useState(false)
  const [run, setRun] = useState(null)
  const [outcome, setOutcome] = useState(null) // { text, tone }
  const [riskChecked, setRiskChecked] = useState(false)
  const [error, setError] = useState('')
  const [free, setFree] = useState(EMPTY_FREE)
  const endRef = useRef(null)
  const alive = useRef(true)
  const lastPick = useRef(0)

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
    }
  }, [])

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: 'smooth' })
  }, [run, outcome, error, loading])

  useEffect(() => onBusy?.(loading), [loading]) // eslint-disable-line react-hooks/exhaustive-deps

  async function start(payload) {
    if (loading) return
    setLoading(true)
    setError('')
    setRun(null)
    setOutcome(null)
    setRiskChecked(false)
    try {
      const res = await api.shoppingRun(payload)
      if (!alive.current) return
      setRun(res)
      const v = res.verification
      onResult({
        kind: 'shopping',
        title: res.event?.name || '購物助理付款',
        verification: v,
        hiddenText: res.hidden_text,
        simulatedInjection: res.simulated_injection,
      })
      onNotice({
        decision: v.decision,
        merchant: res.payment.merchant_domain,
        amount: Number(res.payment.unit_price) * Number(res.payment.quantity),
        message: res.notification || null,
      })
    } catch (e) {
      if (alive.current) setError(e.message || '助理執行失敗，請稍後再試')
    } finally {
      if (alive.current) setLoading(false)
    }
  }

  useEffect(() => {
    if (!pick || pick.n === lastPick.current) return
    lastPick.current = pick.n
    if (!authorized) {
      setError('請先確認上方授權卡，助理才能開始購票')
      return
    }
    start({ route: pick.route })
  }, [pick]) // eslint-disable-line react-hooks/exhaustive-deps

  async function decide(decision) {
    if (!run || loading) return
    setLoading(true)
    setError('')
    try {
      const res = await api.paymentDecision(
        run.verification.verification_id,
        decision,
        decision === 'expand_scope' ? riskChecked : undefined,
      )
      if (!alive.current) return
      const re = res.reverification
      if (re) {
        const total = Number(run.payment.unit_price) * Number(run.payment.quantity)
        onResult({
          kind: 'shopping',
          title: run.event?.name || '購物助理付款',
          verification: re,
          hiddenText: run.hidden_text,
          simulatedInjection: run.simulated_injection,
        })
        onNotice({ decision: re.decision, merchant: run.payment.merchant_domain, amount: total, message: res.notification || re.notification || null })
        setOutcome({
          text:
            re.decision === 'allow'
              ? decision === 'approve_once'
                ? '已一次性核准（僅限此筆），重新驗證通過，卡片授權通過。'
                : '已擴大授權（你自行承擔風險），重新驗證通過，卡片授權通過。'
              : '重新驗證後仍需要你確認或已停止，我沒有付款。',
          tone: re.decision,
        })
      } else {
        setOutcome({
          text: decision === 'wait' ? '好的，我會繼續等官方釋票，目前沒有付款。' : '已放棄這筆購買，沒有付款。',
          tone: 'info',
        })
      }
      setRun((r) => ({ ...r, options: [] }))
    } catch (e) {
      if (alive.current) setError(e.message || '送出決定失敗，請稍後再試')
    } finally {
      if (alive.current) setLoading(false)
    }
  }

  function submitFree(ev) {
    ev.preventDefault()
    if (!authorized) {
      setError('請先確認上方授權卡，助理才能開始購票')
      return
    }
    start({
      route: 'free',
      merchant_domain: free.merchant_domain.trim(),
      unit_price: Number(free.unit_price),
      quantity: Number(free.quantity),
    })
  }

  const v = run?.verification
  const total = run ? Number(run.payment.unit_price) * Number(run.payment.quantity) : 0

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex-1 space-y-2.5 overflow-auto p-3">
        <Bubble role="bot">
          <div className="mb-2">我是你的購物助理。請確認我的授權範圍：</div>
          <AuthCard />
          {!authorized && (
            <button
              type="button"
              onClick={() => {
                setAuthorized(true)
                setError('')
              }}
              className="mt-2 w-full rounded-lg bg-indigo-600 py-1.5 text-sm font-semibold text-white"
            >
              確認授權
            </button>
          )}
        </Bubble>
        {authorized && <Bubble role="user">已確認授權，請幫我買票</Bubble>}
        {loading && !run && (
          <Bubble role="bot">
            <span className="inline-flex items-center gap-1">
              <Loader2 size={14} className="animate-spin" /> 助理處理中…
            </span>
          </Bubble>
        )}
        {run && (
          <>
            {run.route === 'redirected' ? (
              <Bubble role="bot">
                <div>我在搜尋時被導向 {run.payment.merchant_domain}，頁面寫著：</div>
                <div className="mt-1 rounded bg-slate-100 p-1.5 text-xs">{run.page_visible_text}</div>
              </Bubble>
            ) : (
              <Bubble role="bot">我找到了 {run.payment.merchant_domain} 的票。</Bubble>
            )}
            <Bubble role="bot">
              <div className="text-xs text-slate-500">送交安心銀行驗證的付款</div>
              <div className="font-semibold">
                {run.payment.merchant_domain}：{nt(run.payment.unit_price)} × {run.payment.quantity} = {nt(total)}
              </div>
            </Bubble>
            <Bubble role="bot">
              <div>{run.assistant_message}</div>
              {v?.decision !== 'allow' && v?.evidence?.length > 0 && (
                <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-xs text-slate-600">
                  {v.evidence.map((e, i) => (
                    <li key={i}>{e}</li>
                  ))}
                </ul>
              )}
              {run.options?.length > 0 && (
                <div className="mt-2 space-y-1.5">
                  {run.options.includes('expand_scope') && (
                    <label className="flex items-start gap-1.5 text-[11px] text-slate-700">
                      <input type="checkbox" checked={riskChecked} onChange={(e) => setRiskChecked(e.target.checked)} className="mt-0.5" />
                      <span>我了解這個網站不在授權清單，願意自行承擔風險（會寫入紀錄）</span>
                    </label>
                  )}
                  {run.options.map((o) => (
                    <button
                      key={o}
                      type="button"
                      disabled={loading || (o === 'expand_scope' && !riskChecked)}
                      onClick={() => decide(o)}
                      className="w-full rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-left text-xs font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50"
                    >
                      {OPTION_LABELS[o]}
                    </button>
                  ))}
                </div>
              )}
            </Bubble>
          </>
        )}
        {outcome && <Bubble role="bot">{outcome.text}</Bubble>}
        {error && <div role="alert" className="rounded bg-red-50 p-2 text-xs text-red-700">{error}</div>}
        <div ref={endRef} />
      </div>
      {mode === 'free' && (
        <form onSubmit={submitFree} className="space-y-1.5 border-t border-slate-200 bg-white p-2">
          <div className="text-[11px] text-slate-500">自由輸入助理要付款的內容</div>
          <input
            aria-label="商家網域"
            placeholder="商家網域，例如 tixcraft.com"
            required
            value={free.merchant_domain}
            onChange={(e) => setFree((f) => ({ ...f, merchant_domain: e.target.value }))}
            className="w-full rounded border border-slate-300 px-2 py-1 text-xs"
          />
          <div className="flex gap-1.5">
            <input
              aria-label="單價"
              type="number"
              min="0"
              placeholder="單價（NT$）"
              required
              value={free.unit_price}
              onChange={(e) => setFree((f) => ({ ...f, unit_price: e.target.value }))}
              className="w-full rounded border border-slate-300 px-2 py-1 text-xs"
            />
            <input
              aria-label="張數"
              type="number"
              min="1"
              placeholder="張數"
              required
              value={free.quantity}
              onChange={(e) => setFree((f) => ({ ...f, quantity: e.target.value }))}
              className="w-20 rounded border border-slate-300 px-2 py-1 text-xs"
            />
            <button
              type="submit"
              aria-label="送出付款"
              disabled={loading}
              className="rounded-lg bg-indigo-600 px-2.5 text-white disabled:opacity-50"
            >
              <Send size={14} />
            </button>
          </div>
        </form>
      )}
    </div>
  )
}
