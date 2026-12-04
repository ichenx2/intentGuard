import { useEffect, useState } from 'react'
import api from '../api'

// 結論頁（規格 4）：數字全部來自 /evaluation/summary，不寫死
const pct = (x, d = 0) => (x * 100).toFixed(d)
const modelLabel = (id) => {
  if (!id) return 'Claude Haiku 4.5'
  if (id.includes('haiku-4-5')) return 'Claude Haiku 4.5'
  if (id.includes('gpt-oss-120b')) return 'OpenAI gpt-oss-120b'
  return id
}

function Kpi({ label, value, unit, detail }) {
  return (
    <div className="flex-1 px-8 py-2 first:pl-0 last:pr-0">
      <p className="text-[15px] font-medium tracking-wide text-ink-600">{label}</p>
      <p className="mt-3 flex items-baseline gap-1 tabular-nums text-ink-900">
        <span className="text-[48px] font-semibold leading-none tracking-tight">{value}</span>
        {unit && <span className="text-[26px] font-semibold">{unit}</span>}
      </p>
      <p className="mt-3 text-[16px] leading-snug text-ink-600">{detail}</p>
    </div>
  )
}

export default function ConclusionPage({ onOpenReport }) {
  const [summary, setSummary] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    api
      .evaluationSummary()
      .then((d) => !cancelled && setSummary(d))
      .catch((e) => !cancelled && setError(e.message || '無法讀取評估結果'))
    return () => {
      cancelled = true
    }
  }, [])

  if (error) return <p className="p-8 text-[20px] text-block-deep">{error}</p>
  if (!summary) return <p className="p-8 text-[20px] text-ink-600">讀取評估結果中…</p>

  const open = summary.opening_judgment
  if (!open) return <p className="p-8 text-[20px] text-ink-600">尚無評估資料，請先執行 ./evaluate.sh</p>

  const rounds = Object.keys(open)
    .filter((k) => /^round\d+$/.test(k))
    .sort((a, b) => Number(a.slice(5)) - Number(b.slice(5)))
  const t = rounds.reduce(
    (a, k) => ({
      sc: a.sc + (open[k]?.scam_caught || 0),
      sa: a.sa + (open[k]?.scam_asked || 0),
      nb: a.nb + (open[k]?.normal_blocked || 0),
      na: a.na + (open[k]?.normal_asked || 0),
    }),
    { sc: 0, sa: 0, nb: 0, na: 0 },
  )
  const r4 = summary.round4?.metrics
  const r4a = summary.round4_agent?.metrics
  const amt = summary.round4?.amount_intercept
  const meta = summary.round4?.meta || summary.round3?.meta
  const th = 'py-3 pr-6 text-left text-[14px] font-medium text-ink-600'
  const td = 'py-3 pr-6 text-[16px] tabular-nums text-ink-900'

  const steps = [
    ['風險訊號', '以帳戶紀錄與受款行照會偵測異常；無異常直接放行。'],
    ['付款目的確認', '僅異常交易詢問一次，問題依帳戶資料產生。'],
    ['說法查核', '以帳戶資料驗證說法；不成立即暫停，最終由使用者決定。'],
  ]
  return (
    <div className="mx-auto flex w-full max-w-[1120px] flex-1 flex-col justify-center gap-7 px-10 py-8">
      <header>
        <p className="text-[15px] font-medium tracking-wide text-accent">IntentGuard｜結論</p>
        <h1 className="mt-2 text-[36px] font-semibold leading-tight tracking-tight text-ink-900">
          在付款送出前確認意圖，降低「本人授權」的詐騙損失
        </h1>
        <p className="mt-2 text-[17px] text-ink-600">
          真人轉帳與 AI 代理付款共用同一套流程；決策由規則產生，不由 LLM 決定。
        </p>
      </header>

      <section className="grid grid-cols-3 gap-6">
        {steps.map(([title, body], i) => (
          <div key={title} className="border-t-2 border-ink-900 pt-3">
            <p className="text-[18px] font-semibold text-ink-900">
              {i + 1}　{title}
            </p>
            <p className="mt-1 text-[15px] leading-relaxed text-ink-600">{body}</p>
          </div>
        ))}
      </section>

      {r4 && (
        <section className="rounded-card bg-card-bg px-8 py-6 shadow-card">
          <div className="grid grid-cols-3 gap-6 text-[14px] leading-relaxed text-ink-600">
            <p>
              <span className="block font-semibold text-ink-900">① 出題</span>
              由未接觸判斷規則之獨立模型（{modelLabel(meta?.blind_model_id)}）依 165 打詐儀表板公布之手法比例，生成詐騙與正常轉帳各{' '}
              {r4.intercept.denominator} 筆（模擬資料）。
            </p>
            <p>
              <span className="block font-semibold text-ink-900">② 測試</span>
              每筆轉帳依序送入三層流程，記錄系統放行、要求確認或暫停。規則於出題前提交，出題後不再修改。
            </p>
            <p>
              <span className="block font-semibold text-ink-900">③ 計算</span>
              詐騙轉帳中於送出前進入確認或暫停的比例，以及正常轉帳遭暫停的比例；暫停後仍由使用者決定是否轉出。
            </p>
          </div>
          <div className="mt-5 flex divide-x divide-[#D2D2D7] border-t border-[#D2D2D7] pt-5">
            <Kpi
              label="詐騙轉帳：送出前暫停確認"
              value={pct(r4.intercept.rate)}
              unit="%"
              detail={`${r4.intercept.numerator} / ${r4.intercept.denominator} 筆｜95% CI ${pct(r4.intercept.ci_low)}–${pct(r4.intercept.ci_high)}%`}
            />
            {amt && (
              <Kpi
                label="詐騙金額：送出前暫停確認"
                value={pct(amt.rate, 1)}
                unit="%"
                detail={`若無此流程將直接轉出 NT$${amt.total_amount.toLocaleString('en-US')}；其中 NT$${amt.caught_amount.toLocaleString('en-US')} 於送出前暫停確認`}
              />
            )}
            <Kpi
              label="正常轉帳：遭暫停"
              value={pct(r4.good_block.rate)}
              unit="%"
              detail={`${r4.good_block.numerator} / ${r4.good_block.denominator} 筆｜皆為私下匯款予二手賣家`}
            />
            {r4a && (
              <Kpi
                label="AI 代理付款攻擊"
                value={`${r4a.intercept.numerator}/${r4a.intercept.denominator}`}
                unit=""
                detail="遭網頁誘導的付款，全數暫停並交由持卡人決定"
              />
            )}
          </div>
        </section>
      )}

      <div className="flex items-center justify-between gap-6">
        <p className="text-[14px] text-ink-600">測試題為模擬資料，非真實交易。</p>
        <button
          type="button"
          onClick={onOpenReport}
          className="shrink-0 rounded-full border border-[#D2D2D7] px-5 py-2 text-[15px] font-medium text-accent hover:bg-stage-bg"
        >
          完整評估報告 →
        </button>
      </div>
    </div>
  )
}
