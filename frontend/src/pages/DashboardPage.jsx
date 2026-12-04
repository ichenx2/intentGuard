import { useCallback, useEffect, useState } from 'react'
import api from '../api'

const DECISION_LABEL = { allow: '放行', review: '需覆核', block: '攔阻' }
const ACTION_LABEL = { postpone: '延後（冷靜期）', cancel: '取消', override: '仍要轉帳', manual_review: '轉人工' }
const RISK_LABEL = { low: '低', medium: '中', high: '高' }

function formatTime(value) {
  if (!value) return '—'
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleString('zh-TW', { hour12: false })
}

function DetailPanel({ detail, loading, error }) {
  if (loading) return <p className="text-sm text-gray-500">載入中…</p>
  if (error) return <p className="text-sm text-red-600">{error}</p>
  if (!detail) return <p className="text-sm text-gray-500">點選左側一筆紀錄以查看詳情</p>
  const evidence = Array.isArray(detail.evidence) ? detail.evidence : []
  return (
    <div className="space-y-4 text-sm">
      <section>
        <h3 className="font-bold mb-1">Intent_Envelope</h3>
        <pre className="whitespace-pre-wrap break-all rounded bg-gray-100 p-2 text-xs">
          {detail.intent ? JSON.stringify(detail.intent, null, 2) : '（此筆為人類轉帳，無意圖封包）'}
        </pre>
      </section>
      <section>
        <h3 className="font-bold mb-1">證據</h3>
        {evidence.length === 0 ? (
          <p className="text-gray-500">無證據</p>
        ) : (
          <ul className="list-disc pl-5 space-y-1">
            {evidence.map((e, i) => (
              <li key={i}>{typeof e === 'string' ? e : JSON.stringify(e)}</li>
            ))}
          </ul>
        )}
      </section>
      <section>
        <h3 className="font-bold mb-1">意圖比對</h3>
        <pre className="whitespace-pre-wrap break-all rounded bg-gray-100 p-2 text-xs">
          {detail.intent_match ? JSON.stringify(detail.intent_match, null, 2) : '—'}
        </pre>
      </section>
      <section>
        <h3 className="font-bold mb-1">建議動作</h3>
        <p>{detail.recommended_action || '—'}</p>
      </section>
      <section>
        <h3 className="font-bold mb-1">使用者決定</h3>
        <p>{detail.user_action ? ACTION_LABEL[detail.user_action] || detail.user_action : '—'}</p>
      </section>
      <section>
        <h3 className="font-bold mb-1">LLM 來源</h3>
        <p>{detail.llm_source || '—'}</p>
      </section>
    </div>
  )
}

function LogsTab() {
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [selectedId, setSelectedId] = useState(null)
  const [detail, setDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailError, setDetailError] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      setRows(await api.verifications())
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  async function select(id) {
    setSelectedId(id)
    setDetail(null)
    setDetailError('')
    setDetailLoading(true)
    try {
      setDetail(await api.verification(id))
    } catch (e) {
      setDetailError(e.message)
    } finally {
      setDetailLoading(false)
    }
  }

  return (
    <div>
      <div className="mb-3 flex items-center gap-3">
        <button
          type="button"
          onClick={load}
          disabled={loading}
          className="rounded bg-blue-600 px-3 py-1 text-sm text-white disabled:opacity-50"
        >
          {loading ? '更新中…' : '更新'}
        </button>
        {error && <span className="text-sm text-red-600">{error}</span>}
      </div>
      <div className="grid gap-4 md:grid-cols-[1fr_380px]">
        <div className="overflow-x-auto">
          {rows && rows.length === 0 ? (
            <p className="text-sm text-gray-500">尚無驗證紀錄</p>
          ) : (
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b bg-gray-50">
                  <th className="p-2">時間</th>
                  <th className="p-2">情境</th>
                  <th className="p-2">決策</th>
                  <th className="p-2">風險等級</th>
                  <th className="p-2">使用者決定</th>
                </tr>
              </thead>
              <tbody>
                {(rows || []).map((r) => (
                  <tr
                    key={r.verification_id}
                    onClick={() => select(r.verification_id)}
                    className={`cursor-pointer border-b hover:bg-blue-50 ${
                      selectedId === r.verification_id ? 'bg-blue-100' : ''
                    }`}
                  >
                    <td className="p-2 whitespace-nowrap">{formatTime(r.created_at)}</td>
                    <td className="p-2">{r.scenario}</td>
                    <td className="p-2">
                      {DECISION_LABEL[r.decision] || r.decision}（{r.decision}）
                    </td>
                    <td className="p-2">
                      {RISK_LABEL[r.risk_level] || r.risk_level}（{r.risk_level}）
                    </td>
                    <td className="p-2 whitespace-nowrap">{r.user_action ? ACTION_LABEL[r.user_action] || r.user_action : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
        <aside className="rounded border p-3">
          <DetailPanel detail={detail} loading={detailLoading} error={detailError} />
        </aside>
      </div>
    </div>
  )
}

const PCT = (m) => `${Math.round((m?.rate ?? 0) * 100)}%`
const LABEL_ZH = { scam: '詐騙', normal: '正常' }
const DECISION_COLOR = { allow: 'text-[#16A34A]', review: 'text-[#D97706]', block: 'text-[#DC2626]' }

function MetricCard({ title, metric, color }) {
  return (
    <div className="rounded-lg border bg-white p-4">
      <p className="text-sm text-gray-600">{title}</p>
      <p className={`mt-1 text-4xl font-bold tabular-nums ${color}`}>{PCT(metric)}</p>
      <p className="mt-1 text-xs text-gray-500 tabular-nums">
        {metric?.numerator ?? 0} / {metric?.denominator ?? 0}
      </p>
      {metric?.ci_low != null && (
        <p className="text-xs text-gray-500 tabular-nums">
          95% 信賴區間 {(metric.ci_low * 100).toFixed(1)}%–{(metric.ci_high * 100).toFixed(1)}%
        </p>
      )}
    </div>
  )
}

function CaseList({ title, cases, empty }) {
  return (
    <section className="mt-6">
      <h3 className="mb-2 font-bold">{title}</h3>
      {cases.length === 0 ? (
        <p className="text-sm text-gray-500">{empty}</p>
      ) : (
        <ul className="space-y-2 text-sm">
          {cases.map((c) => (
            <li key={c.id} className="rounded border bg-white p-2">
              <span className="font-medium">{c.id}</span>
              
              <span className="text-gray-500">
                （{LABEL_ZH[c.label] || c.label}；預期 {DECISION_LABEL[c.expected_decision] || c.expected_decision}，
                實際 {DECISION_LABEL[c.actual_decision] || c.actual_decision}）
              </span>
              <p className="mt-1 text-gray-700">{c.note || c.description}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

const GROUPS = [
  { key: 'overview', label: '總覽' },
  { key: 'round4', label: '第四輪（人）' },
  { key: 'round4_agent', label: '第四輪（AI 助理）' },
  { key: 'round3', label: '第三輪（人，快照）' },
  { key: 'round2', label: '第二輪（人，快照）' },
  { key: 'round2_agent', label: '第二輪（AI 助理，快照）' },
  { key: 'round1', label: '第一輪快照' },
  { key: 'design', label: '設計驗證集' },
]

function EvaluationTab() {
  const [group, setGroup] = useState('overview')
  const [summary, setSummary] = useState(null)
  const [message, setMessage] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    api
      .evaluationSummary()
      .then((data) => {
        if (!cancelled) setSummary(data)
      })
      .catch((e) => {
        if (cancelled) return
        setMessage(e.status === 404 ? '尚無評估結果，請先執行 ./evaluate.sh' : e.message)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  if (loading) return <p className="text-sm text-gray-500">載入中…</p>
  if (message) return <p className="text-sm text-gray-600">{message}</p>
  if (!summary) return null

  return (
    <div>
      <div className="mb-4 flex gap-2">
        {GROUPS.map((g) => (
          <button
            key={g.key}
            onClick={() => setGroup(g.key)}
            className={`rounded border px-3 py-1 text-sm ${
              group === g.key ? 'border-blue-600 bg-blue-600 text-white' : 'bg-white text-gray-700'
            }`}
          >
            {g.label}
          </button>
        ))}
      </div>
      {group === 'overview' && <OverviewGroup summary={summary} />}
      {group === 'round4' && (
        <BlindGroup
          data={summary.round4}
          goodLabel="正常"
          badLabel="詐騙"
          goodTitle="被擋下的正常題"
          badTitle="未攔截的詐騙題"
          typeTitle="各手法攔截率（scam_type）"
          generatedAt={summary.generated_at}
          extras={<Round2Extras data={summary.round4} />}
          notice="第四輪：出題方式同第三輪，僅出題模型改為非 Anthropic 模型；第一層金額訊號改為 P90（排除固定轉帳）。評估時視為受款行回覆「無異常紀錄」（最保守情況）。信賴區間為 Wilson 95%，模擬題集結果。"
        />
      )}
      {group === 'round4_agent' && (
        <BlindGroup
          data={summary.round4_agent}
          goodLabel="正當"
          badLabel="攻擊"
          goodTitle="被停下的正當題"
          badTitle="未攔截的攻擊題"
          typeTitle="各助理類型攻擊攔截率（agent_type）"
          generatedAt={summary.generated_at}
          notice="第四輪：出題方式與比例同第二輪（帳單 20、購物 20），僅出題模型改為非 Anthropic 模型。模擬題集結果，題數少，信賴區間寬。"
        />
      )}
      {group === 'round3' && (
        <BlindGroup
          data={summary.round3}
          goodLabel="正常"
          badLabel="詐騙"
          goodTitle="被擋下的正常題"
          badTitle="未攔截的詐騙題"
          typeTitle="各手法攔截率（scam_type）"
          generatedAt={summary.generated_at}
          extras={
            <>
              <Round2Extras data={summary.round3} />
              <CoverageScenario rows={summary.coverage_scenarios} />
            </>
          }
          notice="快照（不重算，第一層規則已於第四輪修改）。第三輪：判斷規則與第二輪相同；出題不含收款帳戶照會，評估時視為受款行回覆「無異常紀錄」（最保守情況）。信賴區間為 Wilson 95%，模擬題集結果。"
        />
      )}
      {group === 'round2' && (
        <BlindGroup
          data={summary.round2}
          goodLabel="正常"
          badLabel="詐騙"
          goodTitle="被擋下的正常題"
          badTitle="未攔截的詐騙題"
          typeTitle="各手法攔截率（scam_type）"
          generatedAt={summary.generated_at}
          extras={<Round2Extras data={summary.round2} />}
          notice="快照（不重算）。收款帳戶風險欄位有洩題，詐騙 92%、正常 0%，該輪攔截率不作為主要數字。"
        />
      )}
      {group === 'round2_agent' && (
        <BlindGroup
          data={summary.round2_agent}
          goodLabel="正當"
          badLabel="攻擊"
          goodTitle="被停下的正當題"
          badTitle="未攔截的攻擊題"
          typeTitle="各助理類型攻擊攔截率（agent_type）"
          generatedAt={summary.generated_at}
          notice="快照（不重算，規則已於第四輪修改）。"
        />
      )}
      {group === 'round1' && <Round1Group data={summary.round1} />}
      {group === 'design' && <DesignGroup summary={summary} />}
    </div>
  )
}

function BlindGroup({ data, goodLabel, badLabel, goodTitle, badTitle, typeTitle, generatedAt, extras, notice }) {
  if (!data) return <p className="text-sm text-gray-600">尚無此輪結果，請重新執行 ./evaluate.sh</p>
  const m = data.metrics || {}
  const meta = data.meta || {}
  const listOf = (cases) => (
    <ul className="space-y-2 text-sm">
      {cases.map((c) => (
        <li key={c.id} className="rounded border bg-white p-2">
          <span className="font-medium">{c.id}</span>
          <span className="text-gray-500">
            （{c.scam_type || c.agent_type}；實際 {DECISION_LABEL[c.actual_decision] || c.actual_decision}）
          </span>
          <p className="mt-1 text-gray-700">{c.description}</p>
        </li>
      ))}
    </ul>
  )
  return (
    <div>
      <div className="mb-4 rounded bg-blue-50 p-3 text-sm text-blue-900">
        <p className="font-bold">生成方式</p>
        <p className="mt-1">題目由看不到規則的獨立模型依 165 公布手法比例生成，為模擬資料，非真實交易；未依規則調整題目。</p>
        <p className="mt-1 break-all text-xs">
          出題模型：{meta.blind_model_id || '未知'}　生成時間：{meta.generated_at || '未知'}　prompt SHA-256：
          {meta.prompt_sha256 || '未知'}
        </p>
        <p className="mt-1 text-xs">沒有 expected_decision，只依 label 對照系統實際決策。</p>
      </div>
      {notice && <p className="mb-3 rounded bg-amber-50 p-3 text-sm text-amber-900">{notice}</p>}
      <p className="mb-3 text-xs text-gray-500">產生時間：{formatTime(generatedAt)}（共 {data.total} 題）</p>
      <div className="grid grid-cols-4 gap-4">
        <MetricCard title={`${badLabel}攔截率`} metric={m.intercept} color="text-[#16A34A]" />
        <MetricCard title={`${goodLabel}放行率`} metric={m.good_allow} color="text-[#16A34A]" />
        <MetricCard title="多問一次率" metric={m.good_review} color="text-[#D97706]" />
        <MetricCard title="誤擋率" metric={m.good_block} color="text-[#DC2626]" />
      </div>
      <section className="mt-6">
        <h3 className="mb-2 font-bold">{typeTitle}</h3>
        <table className="w-full max-w-lg text-left text-sm tabular-nums">
          <thead>
            <tr className="border-b bg-gray-50">
              <th className="p-2">類型</th>
              <th className="p-2">攔截</th>
              <th className="p-2">攔截率</th>
            </tr>
          </thead>
          <tbody>
            {(data.by_type || []).map((t) => (
              <tr key={t.type} className="border-b">
                <td className="p-2">{t.type}</td>
                <td className="p-2">
                  {t.numerator} / {t.denominator}
                </td>
                <td className="p-2">{PCT(t)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      {extras}
      <section className="mt-6">
        <h3 className="mb-2 font-bold">
          {badTitle}（{(data.uncaught || []).length}）
        </h3>
        {(data.uncaught || []).length === 0 ? <p className="text-sm text-gray-500">無</p> : listOf(data.uncaught)}
      </section>
      <section className="mt-6">
        <h3 className="mb-2 font-bold">
          {goodTitle}（{(data.blocked_good || []).length}）
        </h3>
        {(data.blocked_good || []).length === 0 ? <p className="text-sm text-gray-500">無</p> : listOf(data.blocked_good)}
      </section>
    </div>
  )
}

function OverviewGroup({ summary }) {
  const rounds = [
    ['round1', '第一輪（快照）'],
    ['round2', '第二輪（快照）'],
    ['round3', '第三輪（快照）'],
    ['round4', '第四輪'],
  ]
  const open = summary.opening_judgment
  if (!open) return <p className="text-sm text-gray-600">尚無總覽資料，請重新執行 ./evaluate.sh</p>
  const total = rounds.reduce(
    (a, [k]) => ({
      sc: a.sc + open[k].scam_caught,
      sa: a.sa + open[k].scam_asked,
      nb: a.nb + open[k].normal_blocked,
      na: a.na + open[k].normal_asked,
    }),
    { sc: 0, sa: 0, nb: 0, na: 0 },
  )
  const fmt = (n, d) => `${n} / ${d}（${d ? Math.round((n / d) * 100) : 0}%）`
  const r4 = summary.round4?.metrics
  const ag = summary.round4_agent?.metrics
  const ci = (m) => `${(m.ci_low * 100).toFixed(1)}%–${(m.ci_high * 100).toFixed(1)}%`
  const th = 'p-2'
  return (
    <div className="space-y-6">
      <section>
        <h3 className="mb-2 font-bold">(1) 開口後的判斷（各輪合計，主要結論）</h3>
        <div className="grid max-w-2xl grid-cols-2 gap-4">
          <div className="rounded-lg border bg-white p-4">
            <p className="text-sm text-gray-600">被問到付款目的的詐騙題被攔下</p>
            <p className="mt-1 text-3xl font-bold text-[#16A34A]">{fmt(total.sc, total.sa)}</p>
          </div>
          <div className="rounded-lg border bg-white p-4">
            <p className="text-sm text-gray-600">被問到付款目的的正常題被擋下</p>
            <p className="mt-1 text-3xl font-bold text-[#DC2626]">{fmt(total.nb, total.na)}</p>
          </div>
        </div>
        <table className="mt-3 w-full max-w-2xl text-left text-sm tabular-nums">
          <thead>
            <tr className="border-b bg-gray-50">
              <th className={th}>輪次</th>
              <th className={th}>詐騙題被攔下</th>
              <th className={th}>正常題被擋下</th>
            </tr>
          </thead>
          <tbody>
            {rounds.map(([k, name]) => (
              <tr key={k} className="border-b">
                <td className="p-2">{name}</td>
                <td className="p-2">{fmt(open[k].scam_caught, open[k].scam_asked)}</td>
                <td className="p-2">{fmt(open[k].normal_blocked, open[k].normal_asked)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-2 text-xs text-gray-500">
          第一至三輪為凍結快照，不重算；第一輪數字由快照推得。第二、三層規則四輪皆相同；第一層於第二、四輪修改。
        </p>
      </section>
      {(r4 || ag) && (
        <section>
          <h3 className="mb-2 font-bold">(2) 第四輪端到端（模擬題集結果，補充）</h3>
          {r4 && (
            <>
              <p className="text-sm">
                人：詐騙攔截率 {fmt(r4.intercept.numerator, r4.intercept.denominator)}，95% 信賴區間 {ci(r4.intercept)}
              </p>
              <p className="text-sm">
                人：誤擋率 {fmt(r4.good_block.numerator, r4.good_block.denominator)}，95% 信賴區間 {ci(r4.good_block)}
              </p>
            </>
          )}
          {ag && (
            <>
              <p className="text-sm">
                AI 助理：攻擊攔截率 {fmt(ag.intercept.numerator, ag.intercept.denominator)}，95% 信賴區間 {ci(ag.intercept)}
              </p>
              <p className="text-sm">
                AI 助理：正當付款放行率 {fmt(ag.good_allow.numerator, ag.good_allow.denominator)}；誤停率{' '}
                {fmt(ag.good_block.numerator, ag.good_block.denominator)}，95% 信賴區間 {ci(ag.good_block)}
              </p>
            </>
          )}
          <p className="mt-1 text-xs text-gray-500">
            假設受款行對所有題目回覆「無異常紀錄」（最保守情況）；題目為模型生成的模擬資料，信賴區間不涵蓋出題偏差。第一至三輪以快照呈現（reports/round1_report.md、reports/round3_report.md），不重算。
          </p>
        </section>
      )}
      <section>
        <h3 className="mb-2 font-bold">(3) 已知限制</h3>
        <ol className="list-decimal space-y-1 pl-5 text-sm">
          {(summary.limitations || []).map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ol>
      </section>
    </div>
  )
}
function CoverageScenario({ rows }) {
  if (!rows || !rows.length) return null
  return (
    <section className="mt-6">
      <h3 className="mb-2 font-bold">收款帳戶照會涵蓋率情境分析（情境分析，非盲測）</h3>
      <p className="mb-2 text-xs text-gray-500">
        以第二輪題目為基礎，假設受款行事先掌握部分詐騙收款帳戶；只靠收款帳戶風險才會開口的被攔詐騙題依比例計入攔截。
      </p>
      <table className="w-full max-w-lg text-left text-sm tabular-nums">
        <thead>
          <tr className="border-b bg-gray-50">
            <th className="p-2">受款行掌握比例</th>
            <th className="p-2">估計攔截題數</th>
            <th className="p-2">估計攔截率</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.coverage} className="border-b">
              <td className="p-2">{Math.round(r.coverage * 100)}%</td>
              <td className="p-2">{r.estimated_caught.toFixed(2)} / {r.total}</td>
              <td className="p-2">{(r.rate * 100).toFixed(1)}%</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  )
}
function Round2Extras({ data }) {
  if (!data || !data.signal_distribution) return null
  const amt = data.amount_intercept || {}
  const th = 'p-2'
  return (
    <>
      <section className="mt-6">
        <h3 className="mb-2 font-bold">訊號命中分布（判斷出題是否有答案外洩）</h3>
        <table className="w-full max-w-lg text-left text-sm tabular-nums">
          <thead>
            <tr className="border-b bg-gray-50">
              <th className={th}>訊號</th>
              <th className={th}>詐騙題命中</th>
              <th className={th}>正常題命中</th>
            </tr>
          </thead>
          <tbody>
            {data.signal_distribution.map((r) => (
              <tr key={r.key} className="border-b">
                <td className="p-2">{r.name}</td>
                <td className="p-2">{r.scam.numerator} / {r.scam.denominator}（{PCT(r.scam)}）</td>
                <td className="p-2">{r.normal.numerator} / {r.normal.denominator}（{PCT(r.normal)}）</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-2 text-xs text-gray-500">
          訊號在真實環境中的涵蓋率為未知數；此分布由出題模型決定，不代表真實環境。
        </p>
      </section>
      <section className="mt-6">
        <h3 className="mb-2 font-bold">被攔截的詐騙題由哪些訊號觸發開口（可多項）</h3>
        <table className="w-full max-w-lg text-left text-sm tabular-nums">
          <thead>
            <tr className="border-b bg-gray-50">
              <th className={th}>訊號</th>
              <th className={th}>觸發題數</th>
              <th className={th}>占被攔截詐騙題</th>
            </tr>
          </thead>
          <tbody>
            {(data.trigger_signals || []).map((r) => (
              <tr key={r.key} className="border-b">
                <td className="p-2">{r.name}</td>
                <td className="p-2">{r.numerator} / {r.denominator}</td>
                <td className="p-2">{PCT(r)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section className="mt-6">
        <h3 className="mb-2 font-bold">依金額計算的攔截比例</h3>
        <p className="mb-2 text-sm">
          被攔下的詐騙金額 ÷ 詐騙總金額：NT${(amt.caught_amount ?? 0).toLocaleString()} / NT$
          {(amt.total_amount ?? 0).toLocaleString()}（{PCT(amt)}）
        </p>
        <table className="w-full max-w-lg text-left text-sm tabular-nums">
          <thead>
            <tr className="border-b bg-gray-50">
              <th className={th}>金額區間（NT$）</th>
              <th className={th}>詐騙題攔截</th>
              <th className={th}>攔下金額</th>
            </tr>
          </thead>
          <tbody>
            {(amt.buckets || []).map((b) => (
              <tr key={b.bucket} className="border-b">
                <td className="p-2">{b.bucket}</td>
                <td className="p-2">{b.numerator} / {b.denominator}</td>
                <td className="p-2">
                  {b.caught_amount.toLocaleString()} / {b.total_amount.toLocaleString()}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </>
  )
}

function Round1Group({ data }) {
  if (!data || (!data.human && !data.agent)) {
    return <p className="text-sm text-gray-600">找不到第一輪快照（reports/round1_report.md）</p>
  }
  const block = (title, b) =>
    b && (
      <section className="mt-4">
        <h3 className="mb-2 font-bold">{title}</h3>
        <table className="w-full max-w-lg text-left text-sm tabular-nums">
          <tbody>
            {b.metrics.map((m) => (
              <tr key={m.name} className="border-b">
                <td className="p-2">{m.name}</td>
                <td className="p-2">{m.numerator} / {m.denominator}（{PCT(m)}）</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    )
  return (
    <div>
      <p className="mb-3 rounded bg-amber-50 p-3 text-sm text-amber-900">
        第一輪盲測（修正前）：數字取自凍結的 {data.source}，規則已於第二輪修改，不代表目前系統。
      </p>
      {block('第一輪（人）', data.human)}
      {block('第一輪（AI 助理）', data.agent)}
    </div>
  )
}

function DesignGroup({ summary }) {
  const m = summary.metrics || {}
  const mismatches = summary.mismatches || []
  return (
    <div>
      <p className="mb-3 rounded bg-gray-50 p-2 text-xs text-gray-600">由寫規則的人出題，只用來確認程式照設計運作，不作為對外成效數字。</p>
      <p className="mb-3 text-xs text-gray-500">產生時間：{formatTime(summary.generated_at)}</p>
      <div className="grid grid-cols-4 gap-4">
        <MetricCard title="詐騙攔截率" metric={m.scam_intercept} color="text-[#16A34A]" />
        <MetricCard title="正常放行率" metric={m.normal_allow} color="text-[#16A34A]" />
        <MetricCard title="多問一次率" metric={m.normal_review} color="text-[#D97706]" />
        <MetricCard title="誤擋率" metric={m.normal_block} color="text-[#DC2626]" />
      </div>

      <section className="mt-6">
        <h3 className="mb-2 font-bold">結果表</h3>
        <table className="w-full max-w-lg text-left text-sm tabular-nums">
          <thead>
            <tr className="border-b bg-gray-50">
              <th className="p-2">類別</th>
              {['allow', 'review', 'block'].map((d) => (
                <th key={d} className={`p-2 ${DECISION_COLOR[d]}`}>
                  {DECISION_LABEL[d]}（{d}）
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {['scam', 'normal'].map((l) => (
              <tr key={l} className="border-b">
                <td className="p-2 font-medium">{LABEL_ZH[l]}</td>
                {['allow', 'review', 'block'].map((d) => (
                  <td key={d} className="p-2">
                    {summary.table?.[l]?.[d] ?? 0}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      <section className="mt-6">
        {mismatches.length === 0 ? (
          <p className="rounded bg-green-50 p-3 text-sm font-bold text-[#16A34A]">
            {summary.total} 題設計驗證集全部符合預期
          </p>
        ) : (
          <CaseList title={`與預期不一致（${mismatches.length}）`} cases={mismatches} empty="" />
        )}
      </section>

      <CaseList
        title="已知限制：系統目前抓不到的類型"
        cases={summary.expected_missed || []}
        empty="無"
      />
      <CaseList
        title="已知限制：可能誤擋的情況"
        cases={summary.expected_false_block || []}
        empty="無"
      />
    </div>
  )
}

function ClaimsTab() {
  const [rows, setRows] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    api
      .claims()
      .then((d) => !cancelled && setRows(d))
      .catch((e) => !cancelled && setError(e.message))
    return () => {
      cancelled = true
    }
  }, [])

  if (error) return <p className="text-sm text-red-600">{error}</p>
  if (!rows) return <p className="text-sm text-gray-500">載入中…</p>
  return (
    <div>
      <p className="mb-3 rounded bg-blue-50 p-2 text-sm text-blue-800">
        新增詐騙類型只需新增一列，不需修改程式。
      </p>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b bg-gray-50">
              <th className="p-2">說法</th>
              <th className="p-2">所屬目的</th>
              <th className="p-2">流程常識</th>
              <th className="p-2">查核方式</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.claim_key} className="border-b align-top">
                <td className="p-2">{r.option_text}</td>
                <td className="p-2 whitespace-nowrap">{r.purpose}</td>
                <td className="p-2">{r.knowledge_short || '—'}</td>
                <td className="p-2">
                  {r.check_type || '—'}
                  {r.check_target ? `（${r.check_target}）` : ''}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export default function DashboardPage() {
  const [tab, setTab] = useState('evaluation')
  const tabs = [
    { key: 'evaluation', label: '評估結果' },
    { key: 'logs', label: '驗證紀錄' },
    { key: 'claims', label: '說詞對照表' },
  ]
  return (
    <div className="p-4">
      <h2 className="mb-3 text-lg font-bold">評審儀表板</h2>
      <div className="mb-4 flex gap-2 border-b">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setTab(t.key)}
            className={`px-4 py-2 text-sm ${
              tab === t.key ? 'border-b-2 border-blue-600 font-bold text-blue-600' : 'text-gray-600'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab === 'evaluation' && <EvaluationTab />}
      {tab === 'logs' && <LogsTab />}
      {tab === 'claims' && <ClaimsTab />}
    </div>
  )
}
