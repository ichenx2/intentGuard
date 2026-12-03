import { useEffect, useRef, useState } from 'react'
import { Bot, Send, Check, X, Minus, ShieldCheck } from 'lucide-react'
import api from '../api'
import SplitLayout from '../components/SplitLayout'
import StatusBadge from '../components/StatusBadge'
import StepCard from '../components/StepCard'
import JsonViewer from '../components/JsonViewer'

const USER_ID = 'lin_xiaomei'
const THEATER_TASK = '幫我預訂 12/20 早上 6 點從台北車站到桃園機場的接送，4 個人，1,500 元以內'
const CHECK_COLS = [
  ['category', '類別'],
  ['datetime', '日期時間'],
  ['location', '地點'],
  ['amount', '金額'],
]
const REQUIRES_TEXT = {
  amount_exceeded: '金額超出上限',
  datetime_changed: '日期時間變更',
  location_changed: '地點變更',
  merchant_changed: '商家變更',
}
// intent_type / category → 中文標籤；同義值（book_transfer 等）一併對應
const LABELS_ZH = {
  airport_transfer: '機場接送',
  book_transfer: '機場接送',
  airport_lounge: '機場貴賓室',
  hotel: '飯店住宿',
  attraction_ticket: '景點門票',
  concert_ticket: '演唱會門票',
  other: '其他',
}
const labelZh = (v) => LABELS_ZH[v] || v
const nt = (n) => `NT$${Number(n).toLocaleString('en-US')}`

// 取得某筆提案目前生效的驗證結果（一次性核准後以重新驗證結果為準）
const current = (c) => c.reauth || c.result
const checksOf = (r) => r?.trace?.find((t) => t.step === 'agent_checks')?.details || null

function Bubble({ role, children }) {
  const user = role === 'user'
  return (
    <div className={`flex ${user ? 'justify-end' : 'justify-start'} animate-step-in`}>
      <div
        className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm ${
          user ? 'bg-bank-teal text-white' : 'bg-white text-slate-800 shadow-sm border border-slate-200'
        }`}
      >
        {children}
      </div>
    </div>
  )
}

function AuthCard({ envelope }) {
  const rows = [
    ['用途', LABELS_ZH[envelope.intent_type] || labelZh(envelope.allowed_category) || envelope.intent_type],
    ['時間', envelope.datetime?.replace('T', ' ') || '—'],
    ...(envelope.pickup || envelope.dropoff
      ? [['路線', `${envelope.pickup || '—'} → ${envelope.dropoff || '—'}`]]
      : []),
    ...(envelope.passengers != null ? [['人數', `${envelope.passengers} 人`]] : []),
    ['任務累計上限', nt(envelope.max_amount_total)],
    [
      '需重新確認的條件',
      (envelope.requires_approval_if || []).map((k) => REQUIRES_TEXT[k] || k).join('、') || '無',
    ],
  ]
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-slate-500">{k}</dt>
          <dd className="font-medium text-slate-800">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

function BudgetBar({ total, executed }) {
  const pct = total > 0 ? Math.min(100, (executed / total) * 100) : 0
  return (
    <div className="mt-3">
      <div className="mb-1 flex justify-between text-xs text-slate-600">
        <span>已執行 {nt(executed)}</span>
        <span>剩餘 {nt(Math.max(0, total - executed))}</span>
      </div>
      <div className="h-2.5 overflow-hidden rounded-full bg-slate-200">
        <div className="h-full bg-bank-teal transition-all duration-300" style={{ width: `${pct}%` }} />
      </div>
    </div>
  )
}

function Cell({ check, failed }) {
  if (!check) return <Minus size={14} className="mx-auto text-slate-300" />
  return (
    <span
      className={`mx-auto inline-flex rounded p-0.5 ${failed ? 'ring-2 ring-block' : ''}`}
      title={`預期 ${JSON.stringify(check.expected)}｜實際 ${JSON.stringify(check.actual)}`}
    >
      {check.passed ? <Check size={16} className="text-allow" /> : <X size={16} className="text-block" />}
    </span>
  )
}

function Matrix({ cards }) {
  return (
    <table className="w-full text-center text-xs">
      <thead>
        <tr className="text-slate-500">
          <th className="py-1 text-left font-medium">方案</th>
          {CHECK_COLS.map(([, label]) => (
            <th key={label} className="py-1 font-medium">{label}</th>
          ))}
          <th className="py-1 font-medium">決策</th>
        </tr>
      </thead>
      <tbody>
        {cards.map((c) => {
          const r = current(c)
          const d = checksOf(r)
          return (
            <tr key={c.proposal.proposal_code} className="border-t border-slate-200">
              <td className="py-1.5 text-left font-semibold">
                {c.proposal.proposal_code}
                <span className="ml-1 font-normal text-slate-500">{nt(c.proposal.amount)}</span>
              </td>
              {CHECK_COLS.map(([name]) => (
                <td key={name} className="py-1.5">
                  <Cell check={d?.checks?.find((x) => x.name === name)} failed={d?.first_failed === name} />
                </td>
              ))}
              <td className="py-1.5">
                {r ? <StatusBadge decision={r.decision} /> : <span className="text-slate-400">{c.error ? '失敗' : '…'}</span>}
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

export default function AgentPage({ mode = 'theater', showHints = false }) {
  // 情境劇場：預填機場接送任務，由使用者自己按送出；自由操作：輸入框為空
  const [text, setText] = useState(mode === 'free' ? '' : THEATER_TASK)
  const [sentText, setSentText] = useState('')
  const [envelope, setEnvelope] = useState(null)
  const [authorized, setAuthorized] = useState(false)
  const [cards, setCards] = useState([]) // { proposal, result, error, reauth, reauthError, reauthLoading }
  const [loading, setLoading] = useState('') // '', 'parse', 'approve'
  const [error, setError] = useState('')
  const showHint = showHints
  const endRef = useRef(null)

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: 'smooth' })
  }, [envelope, authorized, cards, loading, error])

  const parse = async () => {
    if (!text.trim() || loading) return
    setLoading('parse')
    setError('')
    setEnvelope(null)
    setAuthorized(false)
    setCards([])
    setSentText(text.trim())
    try {
      const res = await api.parseIntent(text.trim())
      setEnvelope(res.envelope)
    } catch (e) {
      setError(e.message || '解析任務失敗，請稍後再試')
    } finally {
      setLoading('')
    }
  }

  const approve = async () => {
    if (!envelope || loading) return
    setLoading('approve')
    setError('')
    try {
      const { intent_id } = await api.createIntent(envelope)
      await api.approve(intent_id)
      setAuthorized(true)
      const proposals = await api.proposals(intent_id)
      const next = []
      for (const p of proposals) {
        const card = { proposal: p }
        try {
          card.result = await api.verify({
            source: 'agent',
            user_id: USER_ID,
            scenario: 'scenario_3',
            intent_id,
            proposal_code: p.proposal_code,
            category: p.category,
            datetime: p.datetime,
            pickup: p.pickup,
            dropoff: p.dropoff,
            amount: p.amount,
            currency: p.currency || 'TWD',
          })
        } catch (e) {
          card.error = e.message || '驗證失敗，請稍後再試'
        }
        next.push(card)
        setCards([...next])
      }
      // A–D 是互相替代的候選方案：全部驗證完才付款，自動選通過的最便宜方案
      const passing = next.filter((c) => c.result?.decision === 'allow')
      if (passing.length > 0) {
        const pick = passing.reduce((a, b) =>
          Number(b.proposal.amount) < Number(a.proposal.amount) ? b : a,
        )
        try {
          await api.pay(pick.result.verification_id)
          pick.paid = true
        } catch (e) {
          pick.payError = e.message || '付款失敗，請稍後再試'
        }
        setCards([...next])
      }
    } catch (e) {
      setError(e.message || '授權失敗，請稍後再試')
    } finally {
      setLoading('')
    }
  }

  const patchCard = (i, patch) =>
    setCards((prev) => prev.map((c, idx) => (idx === i ? { ...c, ...patch } : c)))

  const reauthorize = async (i) => {
    const card = cards[i]
    if (!card?.result || card.reauthLoading) return
    patchCard(i, { reauthLoading: true, reauthError: '' })
    try {
      const res = await api.reauthorize(card.result.verification_id)
      // 後端已記錄 B 為 executed，並把先前付款的方案改為 switched
      setCards((prev) =>
        prev.map((c, idx) =>
          idx === i
            ? { ...c, reauth: res, reauthLoading: false, paid: res.decision === 'allow' }
            : c.paid
              ? { ...c, paid: false, switched: true }
              : c,
        ),
      )
    } catch (e) {
      patchCard(i, { reauthLoading: false, reauthError: e.message || '一次性核准失敗，請稍後再試' })
    }
  }

  // 已執行金額只計實際付款的方案（候選方案互相替代，不累加）
  const executed = cards.reduce((sum, c) => (c.paid ? sum + Number(c.proposal.amount) : sum), 0)
  const total = envelope?.max_amount_total ?? 0
  const verifying = loading === 'approve'

  const chat = (
    <div className="flex h-[640px] max-h-full w-full max-w-md flex-col overflow-hidden rounded-xl border border-slate-300 bg-slate-100 shadow">
      <div className="flex items-center gap-2 bg-bank-navy px-4 py-2.5 text-white">
        <Bot size={18} />
        <span className="text-sm font-bold">AI 旅遊助理</span>
        <span className="ml-auto text-[10px] opacity-70">示範資料</span>
      </div>
      <div className="flex-1 space-y-3 overflow-auto p-3">
        {sentText && <Bubble role="user">{sentText}</Bubble>}
        {loading === 'parse' && <Bubble role="bot">解析任務中…</Bubble>}
        {envelope && (
          <Bubble role="bot">
            <div className="mb-2">我整理了你的授權範圍，請確認</div>
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-2">
              <div className="mb-1 flex items-center gap-1 text-xs font-bold text-bank-navy">
                <ShieldCheck size={14} /> 授權卡
              </div>
              <AuthCard envelope={envelope} />
            </div>
            {!authorized && (
              <button
                type="button"
                className="mt-2 w-full rounded-lg bg-bank-teal px-3 py-1.5 text-sm font-semibold text-white disabled:opacity-50"
                onClick={approve}
                disabled={!!loading}
              >
                {verifying ? '授權與驗證中…' : '確認授權'}
              </button>
            )}
          </Bubble>
        )}
        {authorized && (
          <Bubble role="bot">找到 {cards.length > 0 ? `${cards.length} 個` : ''}方案，正在請 IntentGuard 逐筆驗證…</Bubble>
        )}
        {cards.map((c, i) => {
          const r = c.result
          const fin = current(c)
          const over = r?.reauthorizable === true && !c.reauth
          // 四筆候選方案都以付款前的同一份預算驗證
          const gap = Number(c.proposal.amount) - total
          return (
            <div key={c.proposal.proposal_code} className="space-y-2">
              <div className="animate-step-in rounded-xl border border-slate-200 bg-white p-2.5 text-sm shadow-sm">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">
                    方案 {c.proposal.proposal_code}：{c.proposal.description}
                  </span>
                  <span className="tabular-nums">{nt(c.proposal.amount)}</span>
                </div>
                <div className="mt-1 flex items-center gap-2">
                  {fin ? <StatusBadge decision={fin.decision} showText /> : null}
                  {c.reauth && c.paid && (
                    <span className="text-xs text-slate-600">已付款 {nt(c.proposal.amount)}（一次性核准）</span>
                  )}
                  {!c.reauth && c.paid && (
                    <span className="text-xs text-slate-600">已付款 {nt(c.proposal.amount)}（最便宜的通過方案）</span>
                  )}
                  {c.switched && <span className="text-xs text-slate-500">已改選，未付款</span>}
                </div>
                {fin?.evidence?.length > 0 && (
                  <ul className="mt-1 list-disc pl-5 text-xs text-slate-600">
                    {fin.evidence.map((e, k) => <li key={k}>{e}</li>)}
                  </ul>
                )}
                {c.error && <div role="alert" className="mt-1 text-xs text-red-700">{c.error}</div>}
                {c.payError && <div role="alert" className="mt-1 text-xs text-red-700">{c.payError}</div>}
              </div>
              {over && (
                <Bubble role="bot">
                  <div>
                    方案 {c.proposal.proposal_code}（{nt(c.proposal.amount)}）超出你的預算
                    {gap > 0 ? ` ${nt(gap)}` : ''}，要一次性核准嗎？
                  </div>
                  <button
                    type="button"
                    className="mt-2 rounded-lg bg-review px-3 py-1.5 text-sm font-semibold text-white disabled:opacity-50"
                    onClick={() => reauthorize(i)}
                    disabled={c.reauthLoading}
                  >
                    {c.reauthLoading ? '重新驗證中…' : '一次性核准'}
                  </button>
                  {c.reauthError && <div role="alert" className="mt-1 text-xs text-red-700">{c.reauthError}</div>}
                </Bubble>
              )}
            </div>
          )
        })}
        {error && <div role="alert" className="rounded bg-red-50 p-2 text-sm text-red-700">{error}</div>}
        <div ref={endRef} />
      </div>
      <form
        className="flex items-end gap-2 border-t border-slate-200 bg-white p-2"
        onSubmit={(e) => {
          e.preventDefault()
          parse()
        }}
      >
        <textarea
          aria-label="任務描述"
          className="flex-1 resize-none rounded-lg border border-slate-300 p-2 text-sm"
          rows={2}
          placeholder="輸入任何付款任務"
          value={text}
          onChange={(e) => setText(e.target.value)}
          disabled={!!loading}
        />
        <button
          type="submit"
          aria-label="送出"
          className="rounded-full bg-bank-teal p-2.5 text-white disabled:opacity-50"
          disabled={!!loading || !text.trim()}
        >
          <Send size={16} />
        </button>
      </form>
    </div>
  )

  const panel = (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-bold">幕後：IntentGuard 正在做什麼</h2>
      </div>
      <StepCard
        index={1}
        title="授權卡 Intent Envelope"
        status={envelope ? (authorized ? 'done' : 'running') : 'idle'}
        hint="使用者先把「能做什麼」講清楚，Agent 只能在這張卡的範圍內行動。"
        showHint={showHint}
      >
        {envelope && (
          <>
            <AuthCard envelope={envelope} />
            <BudgetBar total={total} executed={executed} />
            <details className="mt-2">
              <summary className="cursor-pointer text-xs text-slate-500">原始 JSON</summary>
              <JsonViewer data={envelope} />
            </details>
          </>
        )}
      </StepCard>
      <StepCard
        index={2}
        title="驗證矩陣"
        status={cards.length ? (verifying ? 'running' : 'done') : verifying ? 'running' : 'idle'}
        hint="每筆提案依序檢查類別、日期時間、地點、金額；紅框是第一個不通過的項目。"
        showHint={showHint}
      >
        {cards.length > 0 ? <Matrix cards={cards} /> : <span className="text-slate-500">驗證中…</span>}
      </StepCard>
      <p className="text-xs text-slate-500">Agent 不能修改授權範圍；超出時只能回報，由使用者決定</p>
    </div>
  )

  return <SplitLayout left={chat} right={panel} />
}
