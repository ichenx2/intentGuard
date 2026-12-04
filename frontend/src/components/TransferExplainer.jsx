import { useState } from 'react'
import { Check, X, ChevronDown, ChevronRight } from 'lucide-react'
import StepCard from './StepCard.jsx'
import StatusBadge from './StatusBadge.jsx'
import JsonViewer from './JsonViewer.jsx'

function ScenarioCard({ scenario }) {
  const [open, setOpen] = useState(true)
  const rows = [
    ['接觸管道', scenario.channel],
    ['發生了什麼', scenario.story],
    ['使用者以為', scenario.victim_belief],
  ]
  return (
    <div className="rounded-lg border border-slate-200 bg-white">
      <button type="button" onClick={() => setOpen(!open)} className="flex w-full items-center gap-1 px-3 py-2 text-xs font-semibold text-slate-700">
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        情境說明：{scenario.label}
      </button>
      {open && (
        <div className="space-y-1 border-t border-slate-100 px-3 py-2">
          {rows.map(([k, v]) => (
            <div key={k} className="flex gap-2 text-xs">
              <span className="w-20 shrink-0 text-slate-500">{k}</span>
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
        <tr className="text-left text-slate-500">
          <th className="py-1 font-medium">項目</th>
          <th className="py-1 font-medium">本次值</th>
          <th className="py-1 font-medium">判斷</th>
        </tr>
      </thead>
      <tbody>
        {rows.map(([k, v, ok]) => (
          <tr key={k} className="border-t border-slate-100">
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
      <span className="w-24 shrink-0 text-slate-500">{label}</span>
      <span className="min-w-0 flex-1 break-words">{children}</span>
    </div>
  )
}

function CallDrawer({ calls }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="rounded-lg border border-slate-200 bg-white">
      <button type="button" onClick={() => setOpen(!open)} className="flex w-full items-center gap-1 px-3 py-2 text-xs font-semibold text-slate-700">
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        本次 API 呼叫（{calls.length}）
      </button>
      {open && (
        <ul className="border-t border-slate-100 px-3 py-2 font-mono text-xs">
          {calls.length === 0 && <li className="text-slate-400">尚無呼叫</li>}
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
    ? '先用規則看收款人、金額與用途，不需要 LLM。'
    : silent.escalate
      ? `第一次轉給這個帳戶、找不到合理用途，且有風險訊號（${(silent.signals || []).filter((x) => (silent.escalate_reasons || []).includes(x.key)).map((x) => x.name).join('、') || '金額'}），所以才問一次。`
      : /房租/.test(silent.inferred_purpose || '')
        ? '房租是每月固定的轉帳，系統直接放行，使用者完全無感。'
        : `收款人與金額都符合平常習慣${silent.inferred_purpose ? `（${silent.inferred_purpose}）` : ''}，系統直接放行，使用者完全無感。`
  h.s2 = !silent
    ? '把這筆轉帳的訊號整理成一份結構化的意圖紀錄。'
    : silent.escalate
      ? '訊號已整理成意圖紀錄：金額與用途都標為可疑，交給第二層確認。'
      : '訊號正常，意圖紀錄只留存、不打擾使用者。'
  h.s3 = ctx
    ? '問題由 LLM 依這個帳戶的證據產生，只問一次，不下結論。'
    : silent && !silent.escalate
      ? '這筆沒有疑點，所以不會問使用者任何問題。'
      : '只有可疑的轉帳才會問一次，問題由 LLM 依帳戶證據產生。'
  h.s4 = cd
    ? cd.hit
      ? `對照表命中：${cd.check_result_text || '說法與實際資料不符'}，用她自己的資料證明對方說的事不成立。`
      : '說法與帳戶資料相符，沒有命中詐騙對照表。'
    : '對照表比對使用者的說法，再去查帳戶資料，不靠 LLM 判斷。'
  h.s5 = !decision
    ? '最後的放行或攔阻，是程式規則決定的。'
    : decision.decision === 'allow'
      ? '規則判斷為放行，整個過程沒有打擾使用者。'
      : `規則判斷為${decision.decision === 'block' ? '攔阻' : '需要確認'}（風險 ${decision.risk_level}），是程式規則決定的，不是 LLM。`
  h.s6 = userAction
    ? '決定權在使用者；選擇的結果已寫入 Audit Log。'
    : decision && decision.decision === 'allow'
      ? '放行的轉帳不需要使用者再做決定。'
      : 'IntentGuard 不替使用者做最終決定：暫停、冷靜期，之後仍由使用者決定。'
  return h
}

const GOAL_BY_CLAIM = {
  cancel_installment: '依客服指示解除分期',
  police_supervised_account: '依檢警指示轉入監管帳戶',
  bank_verify_account: '依銀行人員指示驗證帳戶',
  investment_teacher: '依投資老師指示入金',
  marketplace_prepay: '依網拍賣家要求先匯款',
  relative_new_number: '幫換了新號碼的親友借錢',
}

// 結構化意圖：第一層後只有訊號，user_goal 待確認；第三層後補上 user_goal／claim／一致性
function buildEnvelope({ silent, request, cd }) {
  const amt = Number(request?.amount)
  const signals = []
  if (silent) {
    signals.push(silent.payee_known ? '常用收款人' : '新收款人')
    if (silent.amount_hit) signals.push('高於平常 9 成轉帳')
    signals.push(silent.inferred_purpose ? `推論用途：${silent.inferred_purpose}` : '無合理用途')
  }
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

// first: 第一層回應（含 silent trace）；context: /context/analyze 回應；final: 最終回應（第三層）
export default function TransferExplainer({ mode = 'theater', scenario, loading, first, context, final, calls, request, userAction, purposeKey, showHints = false }) {
  const showHint = showHints

  const silent = stepOf(first, 'silent')?.details
  const ctx = stepOf(context, 'context')?.details
  const claim = stepOf(final, 'claim')
  const needsContext = first?.next_step === 'context_required'
  const decided = final || (first && !needsContext ? first : null)
  const decision = stepOf(decided, 'decision')?.details

  const s1 = silent ? (silent.escalate ? 'review' : 'allow') : loading && !first ? 'running' : 'idle'
  const s2 = silent ? 'done' : 'idle'
  const s3 = ctx ? 'done' : needsContext ? 'running' : 'idle'
  const s4 = claim ? (claim.details.hit ? 'block' : 'done') : 'idle'
  const s5 = decision ? decision.decision : 'idle'

  const cd = claim?.details
  const envelope = first && buildEnvelope({ silent, request, cd })
  const envHighlight = cd ? ['user_goal', 'claim', 'goal_action_consistent'] : []

  const purposeLabel = ctx && purposeKey
    ? context?.purpose_options?.find((o) => o.key === purposeKey)?.label || purposeKey
    : null
  const claimText = cd?.option_text || context?.none_of_above_label || '都不是'

  const hints = buildHints({ silent, ctx, cd, decision, userAction })

  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-bold text-slate-800">幕後：IntentGuard 正在做什麼</h2>
          {mode === 'free' ? (
            <p data-testid="free-banner" className="mt-0.5 text-xs text-slate-500">
              自由操作：輸入任何收款人與金額，看 IntentGuard 如何判斷
            </p>
          ) : (
            <p className="mt-0.5 text-xs text-slate-500">{scenario ? scenario.label : '尚未選擇情境'}</p>
          )}
        </div>
      </div>

      {scenario && <ScenarioCard key={scenario.key} scenario={scenario} />}

      <StepCard index={1} title="第一層 靜默意圖推論（規則）" status={s1} showHint={showHint}
        hint={hints.s1}>
        {silent && (
          <>
            <SignalTable
              rows={[
                ['收款人是否常用', silent.payee_known ? '是' : '否', silent.payee_known],
                ['合理用途推論', silent.inferred_purpose || '無', !!silent.inferred_purpose],
              ]}
            />
            {Array.isArray(silent.signals) && (
              <ul data-testid="signal-list" className="mt-2 space-y-1 border-t border-slate-100 pt-2">
                {silent.signals.map((sg) => {
                  const opened = (silent.escalate_reasons || []).includes(sg.key)
                  return (
                    <li key={sg.key} className="flex items-start gap-2 text-xs">
                      <span className="mt-0.5 shrink-0"><Mark ok={!sg.hit} /></span>
                      <span className="w-20 shrink-0 font-medium">{sg.name}</span>
                      <span className="min-w-0 flex-1 break-words text-slate-600">{sg.fact}</span>
                      {opened && <span className="shrink-0 rounded-full bg-review/10 px-2 py-0.5 text-[11px] text-review">讓系統開口</span>}
                    </li>
                  )
                })}
              </ul>
            )}
            {!silent.escalate && <p className="mt-1 text-xs text-slate-500">未呼叫 LLM，0 ms</p>}
          </>
        )}
      </StepCard>

      <StepCard index={2} title="意圖封套 Intent Envelope" status={s2} showHint={showHint}
        hint={hints.s2}>
        {envelope && <JsonViewer data={envelope} highlight={envHighlight} />}
      </StepCard>

      <StepCard index={3} title="第二層 目的確認（LLM）" status={s3} showHint={showHint}
        hint={hints.s3}>
        {ctx && (
          <>
            <Kv label="模型">{ctx.model_id || '—'}</Kv>
            <Kv label="來源">
              <span className={`rounded-full px-2 py-0.5 text-[11px] ${ctx.llm_source === 'bedrock' ? 'bg-allow/10 text-allow' : 'bg-slate-200 text-slate-700'}`}>
                {ctx.llm_source}
              </span>
            </Kv>
            <Kv label="耗時">{ctx.latency_ms ?? '—'} ms</Kv>
            <Kv label="LLM 問題"><span className="whitespace-pre-wrap">{ctx.question}</span></Kv>
            {final && (
              <Kv label="使用者選擇">
                目的：{purposeLabel || '—'}；說法：{claimText}
              </Kv>
            )}
          </>
        )}
      </StepCard>

      <StepCard index={4} title="第三層 說詞驗證（規則＋資料）" status={s4} showHint={showHint}
        hint={hints.s4}>
        {cd && (
          <>
            <Kv label="說法">{cd.option_text || '（都不是／未選）'}</Kv>
            {cd.knowledge_short && <Kv label="流程常識">{cd.knowledge_short}</Kv>}
            {cd.check_type && <Kv label="查核方式">{CHECK_TYPE_ZH[cd.check_type] || cd.check_type}</Kv>}
            {cd.check_target && <Kv label="查核資料表">{CHECK_TARGET_ZH[cd.check_target] || cd.check_target}</Kv>}
            <Kv label="查核結果">{cd.check_result_text || '—'}</Kv>
          </>
        )}
      </StepCard>

      <StepCard index={5} title="規則引擎決策" status={s5} showHint={showHint}
        hint={hints.s5}>
        {decision && (
          <div className="flex items-center gap-3">
            <StatusBadge decision={decision.decision} size="lg" />
            <span className="text-xs text-slate-600">風險等級：{decision.risk_level}</span>
          </div>
        )}
        <p className="mt-2 text-[11px] text-slate-500">決策由程式規則產生；LLM 只負責理解文字與產生說明</p>
      </StepCard>

      <StepCard index={6} title="使用者最終決定" status={userAction ? 'done' : decided && decided.decision !== 'allow' ? 'running' : 'idle'} showHint={showHint}
        hint={hints.s6}>
        {userAction ? (
          <>
            <Kv label="冷靜期開始">{userAction.details?.postponed_until || '—'}</Kv>
            <Kv label="使用者選擇">{USER_ACTION_LABEL[userAction.details?.user_action] || userAction.details?.user_action}</Kv>
            {userAction.details?.override_at && <Kv label="仍要轉帳時間">{userAction.details.override_at}</Kv>}
          </>
        ) : (
          <p className="text-xs text-slate-500">等待使用者選擇（取消／撥打客服／延後／仍要轉帳）</p>
        )}
        <p className="mt-2 text-[11px] text-slate-500">所有決定寫入 Audit Log</p>
      </StepCard>

      <CallDrawer calls={calls} />
    </div>
  )
}
