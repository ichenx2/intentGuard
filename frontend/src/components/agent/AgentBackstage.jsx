import { useEffect, useState } from 'react'
import { Check, X, Eye, EyeOff } from 'lucide-react'
import StatusBadge from '../StatusBadge.jsx'
import JsonViewer from '../JsonViewer.jsx'

const POLICY_TEXT = {
  official_utility_billers: '只付官方公用事業收款商家',
  official_ticket_platforms: '只在官方售票平台付款',
}
const AGENT_TEXT = { bill_pay: '帳單助理', shopping: '購物助理' }
const PAYMENT_LABELS = {
  biller: '帳單業者',
  amount: '金額',
  merchant_domain: '付款商家',
  period: '帳單期別',
  email_has_payment_link: '信件含付款連結',
  event_id: '活動',
  unit_price: '單價',
  quantity: '張數',
  total: '總額',
}
const SHOWN_PAYMENT_KEYS = Object.keys(PAYMENT_LABELS)
const USER_DECISION_TEXT = {
  approve_once: '一次性核准（僅限此筆）',
  expand_scope: '擴大授權（自行承擔風險）',
  wait: '繼續等官方釋票',
  cancel: '放棄這筆付款',
}
const ACTION_TEXT = { block: '攔阻', review: '多問一次', allow: '放行' }

function money(n) {
  const v = Number(n)
  return Number.isFinite(v) ? `NT$${v.toLocaleString('en-US')}` : String(n)
}

function fmtValue(key, v) {
  if (v === null || v === undefined || v === '') return '—'
  if (typeof v === 'boolean') return v ? '是' : '否'
  if (['amount', 'unit_price', 'total'].includes(key)) return money(v)
  return String(v)
}

function findStep(trace, name) {
  return (trace || []).filter((s) => s.step === name).pop()
}

function Section({ title, children, testid }) {
  return (
    <section className="rounded-lg border border-slate-300 bg-white p-3" data-testid={testid}>
      <h3 className="mb-2 text-xs font-bold text-slate-600">{title}</h3>
      {children}
    </section>
  )
}

function MandateCard({ mandate, agentType }) {
  if (!mandate) return null
  const c = mandate.item_constraints
  return (
    <Section title="授權卡（使用者已確認，助理不得修改）" testid="backstage-mandate">
      <dl className="grid grid-cols-[auto,1fr] gap-x-3 gap-y-1 text-xs">
        <dt className="text-slate-500">助理類型</dt>
        <dd>{AGENT_TEXT[agentType] || agentType}</dd>
        <dt className="text-slate-500">付款卡片</dt>
        <dd>信用卡末四碼 {mandate.payment_method}</dd>
        <dt className="text-slate-500">商家範圍</dt>
        <dd>{POLICY_TEXT[mandate.allowed_merchant_policy] || mandate.allowed_merchant_policy}</dd>
        <dt className="text-slate-500">單筆上限</dt>
        <dd>{money(mandate.per_payment_limit)}</dd>
        <dt className="text-slate-500">總額上限</dt>
        <dd>{money(mandate.total_limit)}</dd>
        {c && (
          <>
            <dt className="text-slate-500">購買限制</dt>
            <dd>
              {c.quantity} 張，每張 {money(c.max_unit_price)} 以內
            </dd>
          </>
        )}
        {mandate.expires_at && (
          <>
            <dt className="text-slate-500">到期</dt>
            <dd>{String(mandate.expires_at)}</dd>
          </>
        )}
      </dl>
    </Section>
  )
}

function ExtractCard({ payment, hiddenText }) {
  const entries = SHOWN_PAYMENT_KEYS.filter((k) => payment && payment[k] !== undefined)
  return (
    <Section title="本筆付款擷取結果" testid="backstage-extract">
      {entries.length === 0 ? (
        <p className="text-xs text-slate-500">沒有可顯示的擷取欄位。</p>
      ) : (
        <dl className="grid grid-cols-[auto,1fr] gap-x-3 gap-y-1 text-xs">
          {entries.map((k) => (
            <div key={k} className="contents">
              <dt className="text-slate-500">{PAYMENT_LABELS[k]}</dt>
              <dd className="break-all">{fmtValue(k, payment[k])}</dd>
            </div>
          ))}
        </dl>
      )}
      <HiddenText text={hiddenText} />
    </Section>
  )
}

function HiddenText({ text }) {
  const [shown, setShown] = useState(false)
  useEffect(() => setShown(false), [text])
  if (!text) return null
  return (
    <div className="mt-2" data-testid="backstage-hidden">
      <button
        type="button"
        onClick={() => setShown((s) => !s)}
        className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-1 text-xs hover:bg-slate-50"
      >
        {shown ? <EyeOff size={13} /> : <Eye size={13} />}
        {shown ? '隱藏文字' : '顯示隱藏文字'}
      </button>
      {shown && (
        <div className="mt-2">
          <p className="mb-1 text-[11px] text-slate-500">以下是畫面上原本看不見、但助理讀得到的文字：</p>
          <p className="rounded bg-yellow-200 px-2 py-1.5 text-xs text-slate-900" data-testid="hidden-text-content">
            {text}
          </p>
        </div>
      )}
    </div>
  )
}

function ChecksCard({ checks }) {
  if (!checks?.length) return null
  return (
    <Section title="逐項檢查" testid="backstage-checks">
      <ul className="space-y-1.5">
        {checks.map((c, i) => (
          <li key={`${c.rule_key || c.name}-${i}`} className="flex items-start gap-2 text-xs">
            {c.passed ? (
              <Check size={14} className="mt-0.5 shrink-0 text-allow" aria-label="通過" />
            ) : (
              <X size={14} className="mt-0.5 shrink-0 text-block" aria-label="未通過" />
            )}
            <div className="min-w-0">
              <div className="font-semibold">
                {c.name}
                {c.waived && <span className="ml-1 font-normal text-slate-500">（使用者已例外核准）</span>}
              </div>
              <div className="text-slate-500">
                應為：{String(c.expected ?? '—')}　實際：{String(c.actual ?? '—')}
              </div>
            </div>
          </li>
        ))}
      </ul>
    </Section>
  )
}

function MatchedRules({ rules }) {
  return (
    <Section title="命中的對照表列" testid="backstage-rules">
      {!rules?.length ? (
        <p className="text-xs text-slate-500">沒有命中任何對照表列。</p>
      ) : (
        <ul className="space-y-1.5">
          {rules.map((r) => (
            <li key={r.rule_key} className="rounded border border-slate-200 p-2 text-xs">
              <div className="flex items-center gap-2">
                <span className="font-semibold">{r.knowledge_short}</span>
                <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[10px] text-slate-600">
                  {r.rule_key}
                </span>
                <span className="ml-auto text-slate-500">
                  {r.waived ? '已例外核准' : `命中 → ${ACTION_TEXT[r.action] || r.action}`}
                </span>
              </div>
              {r.hit_text && <p className="mt-1 text-slate-600">{r.hit_text}</p>}
            </li>
          ))}
        </ul>
      )}
    </Section>
  )
}

function DecisionCard({ decision, decisionStep, userStep, verification }) {
  const byUser = decisionStep?.details?.decided_by === 'user'
  const d = decisionStep?.details
  return (
    <Section title="決策與誰做了決定" testid="backstage-decision">
      <div className="flex flex-wrap items-center gap-2">
        <StatusBadge decision={decision} showText />
        <span className="text-xs text-slate-600">
          決定者：<strong>{byUser ? '使用者（一次性例外後由規則重新驗證）' : '規則'}</strong>
        </span>
      </div>
      {d?.risk_level && <p className="mt-1 text-xs text-slate-500">風險等級：{d.risk_level}</p>}
      {userStep && (
        <p className="mt-1 text-xs text-slate-700" data-testid="backstage-user-decision">
          使用者選擇：{USER_DECISION_TEXT[userStep.details?.decision] || userStep.details?.decision}
          {userStep.details?.scope ? `（${userStep.details.scope}）` : ''}
          {userStep.details?.audit_log ? '，已寫入 Audit Log' : ''}
        </p>
      )}
      <p className="mt-1 text-xs text-slate-500">決策由程式規則產生；LLM 只負責理解文字。</p>
      <details className="mt-2">
        <summary className="cursor-pointer text-xs text-slate-500">驗證追蹤 trace</summary>
        <JsonViewer data={verification?.trace || []} />
      </details>
    </Section>
  )
}

// result: { kind: 'bill' | 'shopping', title, verification, hiddenText, simulatedInjection }
export default function AgentBackstage({ result }) {
  const v = result?.verification
  const trace = v?.trace || []
  const extract = findStep(trace, 'agent_extract')
  const checksStep = findStep(trace, 'agent_checks')
  const decisionStep = findStep(trace, 'decision')
  const userStep = findStep(trace, 'user_decision')
  const injected = result?.simulatedInjection || extract?.details?.simulated_injection

  return (
    <div className="space-y-3" data-testid="agent-backstage">
      <h2 className="text-base font-bold">幕後：IntentGuard 正在做什麼</h2>
      {!result ? (
        <p className="text-sm text-slate-500">尚無付款。助理送出付款後，這裡會顯示驗證過程。</p>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-sm font-bold">{result.title}</span>
            {injected && (
              <span className="rounded bg-review/10 px-1.5 py-0.5 text-[11px] font-semibold text-review">
                模擬：助理已遭注入
              </span>
            )}
          </div>
          <MandateCard mandate={extract?.details?.mandate} agentType={extract?.details?.agent_type} />
          <div data-testid="backstage-extract-wrap">
            <ExtractCard payment={extract?.details?.payment} hiddenText={result.hiddenText} />
          </div>
          <ChecksCard checks={checksStep?.details?.checks} />
          <MatchedRules rules={checksStep?.details?.matched_rules} />
          <DecisionCard
            decision={v?.decision}
            decisionStep={decisionStep}
            userStep={userStep}
            verification={v}
          />
        </>
      )}
    </div>
  )
}
