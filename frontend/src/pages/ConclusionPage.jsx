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

function Kpi({ label, value, detail }) {
  return (
    <div>
      <p className="text-[15px] font-medium text-ink-600">{label}</p>
      <p className="mt-1 text-[44px] font-semibold leading-tight tracking-tight tabular-nums text-ink-900">{value}</p>
      <p className="mt-1 text-[15px] leading-snug text-ink-600">{detail}</p>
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
          <p className="text-[14px] text-ink-600">
            測試資料：以 LLM（{modelLabel(meta?.blind_model_id)}）依 165 打詐儀表板之手法比例生成之模擬交易；出題模型無法取得系統的判斷規則
          </p>
          <div className="mt-4 grid grid-cols-[120px_1fr_1fr_1fr] items-start gap-x-8 gap-y-6 border-t border-[#D2D2D7] pt-5">
            <p className="pt-1 text-[16px] font-semibold text-ink-900">本人轉帳</p>
            <Kpi
              label="詐騙轉帳"
              value={`${r4.intercept.numerator} / ${r4.intercept.denominator}`}
              detail="於送出前暫停並確認"
            />
            {amt && (
              <Kpi
                label="詐騙金額"
                value={`${(amt.caught_amount / 10000).toFixed(1)} 萬元`}
                detail={`詐騙總額 ${(amt.total_amount / 10000).toFixed(1)} 萬元中，${pct(amt.rate, 1)}% 於送出前暫停確認`}
              />
            )}
            <Kpi
              label="正常轉帳遭暫停"
              value={`${r4.good_block.numerator} / ${r4.good_block.denominator}`}
              detail="皆為私下匯款予二手賣家"
            />
            {r4a && (
              <>
                <p className="border-t border-[#E8E8ED] pt-6 text-[16px] font-semibold text-ink-900">AI 代理付款</p>
                <div className="border-t border-[#E8E8ED] pt-5">
                  <Kpi
                    label="遭網頁誤導的 AI 付款"
                    value={`${r4a.intercept.numerator} / ${r4a.intercept.denominator}`}
                    detail="全數暫停，由持卡人確認後才付款"
                  />
                </div>
                <div className="border-t border-[#E8E8ED] pt-5">
                  <Kpi
                    label="正當的 AI 付款遭暫停"
                    value={`${r4a.good_block.numerator} / ${r4a.good_block.denominator}`}
                    detail="持卡人確認後即可完成付款"
                  />
                </div>
                <div className="border-t border-[#E8E8ED]" />
              </>
            )}
          </div>
        </section>
      )}

      <div className="flex items-center justify-between gap-6">
        <p className="text-[14px] text-ink-600">暫停不等於阻止：使用者確認後仍可付款。</p>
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
