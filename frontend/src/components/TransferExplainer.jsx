import { useEffect, useState } from 'react'
import { Check, X, ChevronDown, ChevronRight } from 'lucide-react'
import JsonViewer from './JsonViewer.jsx'

function ScenarioCard({ scenario }) {
  const [open, setOpen] = useState(true)
  const rows = [
    ['接觸管道', scenario.channel],
    ['發生了什麼', scenario.story],
    ['使用者以為', scenario.victim_belief],
  ]
  return (
    <div className="rounded-lg border border-line bg-white">
      <button type="button" onClick={() => setOpen(!open)} className="flex w-full items-center gap-1 px-3 py-2 text-xs font-semibold text-ink-600">
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        情境說明：{scenario.label}
      </button>
      {open && (
        <div className="space-y-1 border-t border-line px-3 py-2">
          {rows.map(([k, v]) => (
            <div key={k} className="flex gap-2 text-xs">
              <span className="w-20 shrink-0 text-ink-600">{k}</span>
              <span className="min-w-0 flex-1 break-words">{v}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export const USER_ACTION_LABEL = { postpone: '延後（冷靜期）', cancel: '取消', override: '仍要轉帳', manual_review: '轉人工' }

const CHECK_TYPE_ZH = {
  table_empty: '查詢分期設定表是否有資料',
  account_not_in_list: '比對官方帳戶清單',
  no_matching_einvoice: '比對電子發票紀錄',
  not_in_payees: '比對常用收款人',
  none: '依流程常識判斷',
}
const CHECK_TARGET_ZH = {
  installments: '分期設定表',
  gov_accounts: '官方帳戶清單',
  licensed_broker_accounts: '合法券商帳戶清單',
  einvoice_records: '電子發票紀錄',
  payees: '常用收款人',
}

const stepOf = (res, key) => res?.trace?.find((t) => t.step === key)

function Mark({ ok }) {
  return ok ? <Check size={14} className="inline text-allow" /> : <X size={14} className="inline text-block" />
}

function SignalTable({ rows }) {
  return (
    <table className="w-full text-xs tabular-nums">
      <thead>
        <tr className="text-left text-ink-600">
          <th className="py-1 font-medium">項目</th>
          <th className="py-1 font-medium">本次值</th>
          <th className="py-1 font-medium">判斷</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([k, v, ok]) => (
          <tr key={k} className="border-t border-line">
            <td className="py-1">{k}</td>
            <td className="py-1">{v}</td>
            <td className="py-1"><Mark ok={ok} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function Kv({ label, children }) {
  return (
    <div className="flex gap-2 py-0.5 text-xs">
      <span className="w-24 shrink-0 text-ink-600">{label}</span>
      <span className="min-w-0 flex-1 break-words">{children}</span>
    </div>
  )
}

function CallDrawer({ calls }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="rounded-lg border border-line bg-white">
      <button type="button" onClick={() => setOpen(!open)} className="flex w-full items-center gap-1 px-3 py-2 text-xs font-semibold text-ink-600">
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        本次 API 呼叫（{calls.length}）
      </button>
      {open && (
        <ul className="border-t border-line px-3 py-2 font-mono text-xs">
          {calls.length === 0 && <li className="text-ink-400">尚無呼叫</li>}
          {calls.map((c, i) => (
            <li key={i} className="flex justify-between py-0.5">
              <span>{c.method} {c.path}</span>
              <span className={c.status >= 400 || c.status === 0 ? 'text-block' : 'text-allow'}>{c.status || 'ERR'}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

// 講稿提示依實際結果產生；未有結果時顯示中性說明（不會出現房租講稿）
function buildHints({ silent, ctx, cd, decision, userAction }) {
  const h = {}
  h.s1 = !silent
    ? '以規則檢查收款人、金額與用途，不呼叫 LLM。'
    : silent.escalate
      ? `首次往來帳戶、無可推論之合理用途，且命中風險訊號（${(silent.signals || []).filter((x) => (silent.escalate_reasons || []).includes(x.key)).map((x) => x.name).join('、') || '金額'}），因此進入付款目的確認。`
      : /房租/.test(silent.inferred_purpose || '')
        ? '每月固定之房租轉帳，直接放行，使用者無感。'
        : `收款人與金額均符合歷史習慣${silent.inferred_purpose ? `（${silent.inferred_purpose}）` : ''}，直接放行，使用者無感。`
  h.s2 = !silent
    ? '將交易訊號整理為結構化意圖紀錄（Intent Envelope）。'
    : silent.escalate
      ? '意圖紀錄已建立：金額與用途標記為異常，進入第二層確認。'
      : '訊號正常，意圖紀錄僅留存，不打擾使用者。'
  h.s3 = ctx
    ? '確認問題由 LLM 依帳戶證據產生；僅詢問一次，不做結論。'
    : silent && !silent.escalate
      ? '本筆交易無異常，不發出確認問題。'
      : '僅異常交易會觸發確認問題，由 LLM 依帳戶證據產生。'
  h.s4 = cd
    ? cd.hit
      ? `對照表命中：${cd.check_result_text || '說法與實際資料不符'}；以帳戶自身資料證明對方說法不成立。`
      : '說法與帳戶資料相符，未命中詐騙手法對照表。'
    : '以手法對照表比對使用者說法，再查核帳戶資料，不依賴 LLM 判斷。'
  h.s5 = !decision
    ? '最終放行或攔阻由程式規則決定。'
    : decision.decision === 'allow'
      ? '規則判定放行，全程未打擾使用者。'
      : `規則判定：${decision.decision === 'block' ? '攔阻' : '需進一步確認'}（風險等級 ${decision.risk_level}）；決策由程式規則產生，非 LLM。`
  h.s6 = userAction
    ? '最終決定權在使用者；選擇結果已寫入 Audit Log。'
    : decision && decision.decision === 'allow'
      ? '放行交易無需使用者再次決定。'
      : 'IntentGuard 不替使用者做最終決定：暫停、冷靜期，之後仍由使用者決定。'
  return h
}

const GOAL_BY_CLAIM = {
  cancel_installment: '依購物平台客服指示處理訂單',
  police_supervised_account: '依檢警機關指示配合調查',
  bank_verify_account: '依銀行人員指示進行帳戶驗證',
  investment_teacher: '投資平台入金，依專人指示匯款',
  broker_settlement: '申購股票或基金，匯入券商帳戶',
  platform_purchase: '於購物平台下單，付款給商家',
  repay_acquaintance: '還款給認識的人',
  marketplace_prepay: '向個人賣家購買商品，先行匯款',
  relative_new_number: '借款或周轉給親友',
}

// 結構化意圖：第一層後只有訊號，user_goal 待確認；第三層後補上 user_goal／claim／一致性
function buildEnvelope({ silent, request, cd }) {
  const amt = Number(request?.amount)
  // signals 直接使用後端回傳的四項訊號（金額、收款帳戶、轉帳當下、累積加碼）
  const signals = Array.isArray(silent?.signals)
    ? silent.signals.map((sg) => ({ key: sg.key, name: sg.name, hit: !!sg.hit, fact: sg.fact }))
    : []
  const env = {
    requested_action: Number.isFinite(amt) ? `轉帳 NT$${amt.toLocaleString('en-US')}` : '轉帳',
    recipient: silent ? (silent.payee_known ? '常用收款人' : '首次往來帳戶') : '—',
    signals,
    user_goal: '待確認',
  }
  if (cd && cd.claim_key) {
    env.user_goal = GOAL_BY_CLAIM[cd.claim_key] || cd.option_text
    env.claim = cd.option_text
    env.goal_action_consistent = !cd.hit
  } else if (cd) {
    env.user_goal = '使用者未選擇說法'
  }
  return env
}


const STEPS = [
  { key: 'see', label: '① 風險訊號' },
  { key: 'ask', label: '② 付款目的' },
  { key: 'check', label: '③ 說法查核' },
  { key: 'decide', label: '④ 決策' },
]

const DOT = { idle: 'bg-ink-400', allow: 'bg-allow', review: 'bg-review', block: 'bg-block' }
const PILL = {
  allow: ['放行', 'bg-allow-soft text-allow'],
  review: ['進一步確認', 'bg-review-soft text-review'],
  block: ['暫停', 'bg-block-soft text-block'],
}
function StatePill({ status }) {
  const p = PILL[status]
  if (!p) return null
  return <span className={`shrink-0 whitespace-nowrap rounded-chip px-2.5 py-0.5 text-tag ${p[1]}`}>{p[0]}</span>
}

const DECISION_TEXT = {
  allow: ['已放行', 'text-allow-deep'],
  review: ['交由使用者確認', 'text-review-deep'],
  block: ['暫停交易，啟動 30 分鐘冷靜期', 'text-block-deep'],
}

function Tag({ on }) {
  return (
    <span
      className={
        'inline-flex h-7 w-16 shrink-0 items-center justify-center rounded-md text-tag ' +
        (on ? 'bg-review-soft text-review-deep' : 'border border-line bg-card-bg text-ink-400')
      }
    >
      {on ? '命中' : '未命中'}
    </span>
  )
}

// 每張卡片的「技術細節」：預設收合，供 Q&A 使用
function TechDetails({ children }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="mt-4 border-t border-line pt-3">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1 text-tag text-ink-600"
      >
        {open ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
        技術細節
      </button>
      {open && <div className="mt-2 space-y-2 text-sm">{children}</div>}
    </div>
  )
}

function firstSentence(text) {
  if (!text) return ''
  const i = text.indexOf('。')
  return i >= 0 ? text.slice(0, i + 1) : text
}

// first: 第一層回應（含 silent trace）；context: /context/analyze 回應；final: 最終回應（第三層）
export default function TransferExplainer({ mode = 'theater', scenario, loading, first, context, final, calls, request, userAction, purposeKey, showHints = false }) {
  const [viewed, setViewed] = useState(null) // 使用者點進度列回看的步驟；null＝跟隨最新

  const silent = stepOf(first, 'silent')?.details
  const ctx = stepOf(context, 'context')?.details
  const claim = stepOf(final, 'claim')
  const needsContext = first?.next_step === 'context_required'
  const decided = final || (first && !needsContext ? first : null)
  const decision = stepOf(decided, 'decision')?.details
  const cd = claim?.details

  // 各步驟是否已出現
  const reached = {
    see: !!(silent || (loading && !first)),
    ask: !!(needsContext || ctx),
    check: !!cd,
    decide: !!decision,
  }
  const latest = ['decide', 'check', 'ask', 'see'].find((k) => reached[k]) || null
  const current = viewed && reached[viewed] ? viewed : latest
  useEffect(() => setViewed(null), [latest]) // 新步驟出現時回到最新卡片

  const envelope = first && silent ? buildEnvelope({ silent, request, cd }) : null
  const envHighlight = cd ? ['user_goal', 'claim', 'goal_action_consistent'] : []
  const hints = buildHints({ silent, ctx, cd, decision, userAction })

  const purposeLabel = ctx && purposeKey
    ? context?.purpose_options?.find((o) => o.key === purposeKey)?.label || purposeKey
    : null
  const claimText = cd?.option_text || context?.none_of_above_label || '都不是'

  // 旁白（一句話）
  let narration
  let card = null
  if (!latest) {
    narration = scenario
      ? firstSentence(scenario.story)
      : mode === 'free'
        ? '自由操作：輸入收款人與金額，即時檢視判斷結果。'
        : '尚未選擇情境。'
    card = {
      status: 'idle',
      title: 'IntentGuard 待命中',
      body: <p className="text-ink-600">等待交易請求。驗證流程：風險訊號 → 付款目的 → 說法查核 → 決策。</p>,
    }
  } else if (latest === 'see' && !silent) {
    narration = '第一層：檢查風險訊號…'
  } else if (latest === 'see') {
    narration = silent.escalate ? '偵測到風險訊號，進入付款目的確認' : '未偵測到風險訊號，直接放行'
  } else if (latest === 'ask') {
    narration = ctx ? '第二層：確認付款目的' : '依帳戶資料產生確認問題…'
  } else if (latest === 'check') {
    narration = cd.hit ? `第三層查核：說法與帳戶資料不符（${cd.check_result_text || ''}）` : '第三層查核：說法與帳戶資料相符'
  } else {
    narration = decision.decision === 'allow' ? '決策：放行' : '決策：暫停交易，最終由使用者決定'
  }

  // 目前卡片
  if (current === 'see') {
    const sigs = Array.isArray(silent?.signals) ? silent.signals : []
    const hitN = sigs.filter((s) => s.hit).length
    card = {
      status: !silent ? 'idle' : silent.escalate ? 'review' : 'allow',
      title: !silent ? '風險訊號檢查' : silent.escalate ? `偵測到 ${hitN} 項風險訊號 → 確認付款目的` : '未偵測到風險訊號 → 直接放行',
      hint: showHints ? [hints.s1, hints.s2].join(' ') : null,
      body: sigs.length > 0 && (
        <ul data-testid="signal-list" className="space-y-3">
          {sigs.slice(0, 4).map((sg) => (
            <li key={sg.key} className="flex items-start gap-3">
              <Tag on={!!sg.hit} />
              <span className="min-w-0 flex-1 break-words">
                <span className="font-medium">{sg.name}</span>：{sg.fact}
              </span>
            </li>
          ))}
        </ul>
      ),
      tech: silent && (
        <>
          {scenario && <ScenarioCard scenario={scenario} />}
          <SignalTable
            rows={[
              ['收款人是否常用', silent.payee_known ? '是' : '否', silent.payee_known],
              ['合理用途推論', silent.inferred_purpose || '無', !!silent.inferred_purpose],
            ]}
          />
          <div className="text-xs font-semibold text-ink-600">意圖封套 Intent Envelope</div>
          {envelope && <JsonViewer data={envelope} highlight={envHighlight} />}
          {!silent.escalate && <p className="text-xs text-ink-400">未呼叫 LLM，0 ms</p>}
        </>
      ),
    }
  } else if (current === 'ask') {
    card = {
      status: 'idle',
      title: ctx ? '付款目的確認' : '依帳戶資料產生確認問題…',
      hint: showHints ? hints.s3 : null,
      body: ctx ? (
        <div className="space-y-3">
          <p className="whitespace-pre-wrap">{ctx.question}</p>
          {final && <p className="text-ink-600">使用者選擇：{purposeLabel || '—'}；{claimText}</p>}
        </div>
      ) : (
        <div className="h-1 overflow-hidden rounded-chip bg-line">
          <div className="h-full w-1/3 animate-pulse bg-ink-400" />
        </div>
      ),
      tech: ctx && (
        <>
          <Kv label="模型">{ctx.model_id || '—'}</Kv>
          <Kv label="來源">{ctx.llm_source}</Kv>
          <Kv label="耗時">{ctx.latency_ms ?? '—'} ms</Kv>
        </>
      ),
    }
  } else if (current === 'check') {
    card = {
      status: cd.hit ? 'block' : 'allow',
      title: cd.hit ? `說法「${cd.option_text}」→ 查核結果：矛盾` : `說法「${cd.option_text || claimText}」→ 查核結果：相符`,
      hint: showHints ? hints.s4 : null,
      body: (
        <div className="space-y-3">
          {cd.knowledge_short && <p><span className="text-ink-600">流程常識：</span>{cd.knowledge_short}</p>}
          <p><span className="text-ink-600">查核結果：</span>{cd.check_result_text || '—'}</p>
        </div>
      ),
      tech: (
        <>
          <Kv label="說法">{cd.option_text || '（都不是／未選）'}</Kv>
          {cd.check_type && <Kv label="查核方式">{CHECK_TYPE_ZH[cd.check_type] || cd.check_type}</Kv>}
          {cd.check_target && <Kv label="查核資料表">{CHECK_TARGET_ZH[cd.check_target] || cd.check_target}</Kv>}
        </>
      ),
    }
  } else if (current === 'decide') {
    const [text, color] = DECISION_TEXT[decision.decision] || [decision.decision, 'text-ink-900']
    card = {
      status: decision.decision,
      title: text,
      titleClass: color,
      hint: showHints ? [hints.s5, hints.s6].join(' ') : null,
      body: (
        <div className="space-y-3">
          <p className="text-ink-600">決策由規則產生；LLM 僅負責理解文字與產生問題</p>
          {scenario?.conclusion && decision.decision !== 'allow' && <p className="font-medium">{scenario.conclusion}</p>}
          {userAction && (
            <p>使用者最終選擇：{USER_ACTION_LABEL[userAction.details?.user_action] || userAction.details?.user_action}</p>
          )}
        </div>
      ),
      tech: (
        <>
          <Kv label="風險等級">{decision.risk_level}</Kv>
          {userAction?.details?.postponed_until && <Kv label="冷靜期開始">{userAction.details.postponed_until}</Kv>}
          {userAction?.details?.override_at && <Kv label="仍要轉帳時間">{userAction.details.override_at}</Kv>}
          <CallDrawer calls={calls} />
        </>
      ),
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4">
      

      <nav aria-label="進度" className="flex shrink-0 gap-3">
        {STEPS.map((s) => {
          const on = reached[s.key]
          const active = s.key === current
          return (
            <button
              key={s.key}
              type="button"
              disabled={!on}
              onClick={() => setViewed(s.key === latest ? null : s.key)}
              className={
                'flex-1 border-t-[3px] pt-2 text-left text-[15px] transition-colors duration-200 ' +
                (active
                  ? 'border-accent font-semibold text-ink-900'
                  : on
                    ? 'border-ink-900/70 text-ink-600 hover:text-ink-900'
                    : 'border-line text-ink-400')
              }
            >
              {s.label}
            </button>
          )
        })}
      </nav>
      <div data-testid="narration" className="flex h-24 shrink-0 items-center overflow-hidden text-narration text-ink-900">
        <p className="line-clamp-2">{narration}</p>
      </div>

      {/* 目前卡片：一次一張，最多占 70% */}
      <div className="min-h-0 flex-1">
        {card && (
          <section
            key={current}
            className={`max-h-full overflow-auto rounded-card bg-card-bg p-6 text-card-body text-ink-900 shadow-card animate-step-in`}
          >
            <h2 className={`flex items-center gap-2 text-card-title ${card.titleClass || ''}`}>
              <span>{card.title}</span>
              <StatePill status={card.status} />
            </h2>
            {card.hint && <p className="mt-2 text-sm italic text-ink-600">{card.hint}</p>}
            {card.body && <div className="mt-4">{card.body}</div>}
            {card.tech && <TechDetails key={current}>{card.tech}</TechDetails>}
          </section>
        )}
      </div>
    </div>
  )
}
