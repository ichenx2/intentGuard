import { useEffect, useState } from 'react'
import { ChevronLeft, ShieldAlert, Check, X, TriangleAlert, Search, MessageSquareQuote, Phone, Timer, PhoneOff, Users } from 'lucide-react'
import api from '../../api.js'

const BTN =
  'w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-left text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-60'

function Sheet({ onBack, children }) {
  return (
    <div role="dialog" aria-modal="true" className="absolute inset-0 z-20 flex items-end bg-black/45">
      <div className="max-h-[92%] w-full animate-slide-up overflow-auto rounded-t-3xl bg-white p-5">
        <div className="mb-3 flex items-start gap-2">
          {onBack && (
            <button type="button" onClick={onBack} aria-label="返回" className="mt-0.5 rounded p-1 hover:bg-slate-100">
              <ChevronLeft size={18} />
            </button>
          )}
          <div>
            <h2 className="text-lg font-bold text-bank-navy">交易安全確認</h2>
            <p className="text-[11px] text-slate-500">安心銀行 × IntentGuard</p>
          </div>
        </div>
        {children}
      </div>
    </div>
  )
}

// 帳戶證據徽章：第一層證據＋最近消費
function badgesFrom(first, question) {
  const list = (first?.evidence || []).filter((e) => e !== '無合理用途')
  if (/購物平台/.test(question || '')) list.push('11/28 購物平台訂單')
  return list.map((e) => e.replace(/^金額為平時/, '金額為平常'))
}

// 第二層：選目的 → （購物追問）→ 說法清單
export function ContextSheet({ context, first, baseRequest, onResult, onCall }) {
  const [purpose, setPurpose] = useState(null)
  const [followUp, setFollowUp] = useState(null)
  const [claims, setClaims] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const needsFollowUp = purpose === 'shopping' && followUp === null

  async function submit(p, f, claim) {
    setLoading(true)
    setError('')
    try {
      const res = await api.verify({
        ...baseRequest,
        verification_id: context.verification_id,
        answer: { purpose: p, follow_up_personal_account: p === 'shopping' ? f : null, claim: claim || null },
      })
      onCall?.('POST', '/transaction/verify', 200)
      onResult(res, p, claim ? claims?.find((c) => c.claim_key === claim)?.option_text || null : null)
    } catch (err) {
      onCall?.('POST', '/transaction/verify', err?.status ?? 0)
      setError(err?.message || '驗證失敗，請稍後再試')
      setLoading(false)
    }
  }
  async function loadClaims(p) {
    setLoading(true)
    setError('')
    try {
      setClaims(await api.claims(p))
      onCall?.('GET', '/claims', 200)
    } catch (err) {
      onCall?.('GET', '/claims', err?.status ?? 0)
      setError(err?.message || '無法取得說法清單，請稍後再試')
    } finally {
      setLoading(false)
    }
  }
  async function choosePurpose(key) {
    setPurpose(key)
    setFollowUp(null)
    setClaims(null)
    if (key === 'other') await submit(key, null, null)
    else if (key !== 'shopping') await loadClaims(key)
  }
  async function chooseFollowUp(v) {
    setFollowUp(v)
    await loadClaims('shopping')
  }
  function back() {
    if (purpose === 'shopping' && followUp !== null) {
      setFollowUp(null)
      setClaims(null)
    } else {
      setPurpose(null)
      setFollowUp(null)
      setClaims(null)
    }
    setError('')
  }

  const badges = badgesFrom(first, context.question)
  return (
    <Sheet onBack={purpose !== null && !loading ? back : undefined}>
      <div key={`${purpose}-${followUp}`} className="space-y-3 animate-step-in">
        {purpose === null && (
          <>
            <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-800">{context.question}</p>
            {badges.length > 0 && (
              <div className="flex flex-wrap gap-1.5">
                {badges.map((b) => (
                  <span key={b} className="rounded-full border border-review/40 bg-review/10 px-2.5 py-0.5 text-xs text-review">{b}</span>
                ))}
              </div>
            )}
            <div className="space-y-2">
              {context.purpose_options.map((o) => (
                <button key={o.key} type="button" disabled={loading} className={BTN} onClick={() => choosePurpose(o.key)}>
                  {o.label}
                </button>
              ))}
            </div>
          </>
        )}
        {purpose !== null && needsFollowUp && (
          <div className="space-y-2">
            <p className="text-sm font-medium">{context.follow_up.question}</p>
            {context.follow_up.options.map((o) => (
              <button key={String(o.key)} type="button" disabled={loading} className={BTN} onClick={() => chooseFollowUp(o.key)}>
                {o.label}
              </button>
            ))}
          </div>
        )}
        {purpose !== null && purpose !== 'other' && !needsFollowUp && claims && (
          <div className="space-y-2">
            <p className="text-sm font-medium">請選擇最接近的說法：</p>
            {claims.map((c) => (
              <button key={c.claim_key} type="button" disabled={loading} className={BTN} onClick={() => submit(purpose, followUp, c.claim_key)}>
                {c.option_text}
              </button>
            ))}
            <button type="button" disabled={loading} className={BTN} onClick={() => submit(purpose, followUp, null)}>
              {context.none_of_above_label || '都不是'}
            </button>
          </div>
        )}
        {loading && <p className="text-sm text-slate-500">處理中…</p>}
        {error && <p role="alert" className="text-sm text-block">{error}</p>}
      </div>
    </Sheet>
  )
}

// 第三層結果：暫停轉帳（琥珀／紅）→ 冷靜期 → 仍要轉帳二次確認 → 完成／轉人工
const COOLDOWN_SECONDS = 30 * 60

const mmss = (n) => `${String(Math.floor(n / 60)).padStart(2, '0')}:${String(n % 60).padStart(2, '0')}`
const fmtAmount = (n) => `NT$ ${Number(n).toLocaleString('en-US')}`

// 證據分組：「使用者選擇此說法」之前為疑點，之後（常識短句、查核結果）為查核結果
function groupEvidence(evidence, claimText) {
  const list = evidence || []
  const idx = list.indexOf('使用者選擇此說法')
  if (idx >= 0) {
    return {
      suspicions: list.slice(0, idx),
      chosen: `你選擇的說法：${claimText || '（已選擇）'}`,
      checks: list.slice(idx + 1),
    }
  }
  // 無選擇說法：風險訊號為疑點，其餘（已知／推論等）為查核結果
  const isCheck = (e) => /^(符合|已知|推論|固定)/.test(e)
  return { suspicions: list.filter((e) => !isCheck(e)), chosen: null, checks: list.filter(isCheck) }
}

export function ResultSheet({ result, amount, claimText, onClose, onCall, onFinal, onCooldown, onExecuted }) {
  const [hotline, setHotline] = useState(null)
  const [stage, setStage] = useState('result') // result | cooldown | confirm | done | cancelled | manual
  const [remaining, setRemaining] = useState(COOLDOWN_SECONDS)
  const [skipped, setSkipped] = useState(false)
  const [statement, setStatement] = useState(false)
  const [amountInput, setAmountInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let off = false
    api.hotlines().then((h) => !off && setHotline(h?.[0] || null)).catch(() => {})
    return () => {
      off = true
    }
  }, [])

  useEffect(() => {
    if (stage !== 'cooldown' || remaining <= 0) return undefined
    const t = setInterval(() => setRemaining((r) => Math.max(0, r - 1)), 1000)
    return () => clearInterval(t)
  }, [stage, remaining <= 0])

  useEffect(() => {
    if (stage === 'cooldown') onCooldown?.()
  }, [stage])

  const groups = groupEvidence(result.evidence, claimText)
  const block = result.decision === 'block'
  const tone = block ? 'border-block/40 bg-block/10 text-block' : 'border-review/40 bg-review/10 text-review'
  const cooldownOver = remaining <= 0

  async function act(action, extra, next) {
    setLoading(true)
    setError('')
    try {
      const res = await api.action(result.verification_id, action, extra)
      onCall?.('POST', `/verification/${result.verification_id}/action`, 200)
      onFinal?.(res)
      next(res)
    } catch (err) {
      onCall?.('POST', `/verification/${result.verification_id}/action`, err?.status ?? 0)
      setError(err?.message || '操作失敗，請稍後再試')
    } finally {
      setLoading(false)
    }
  }

  const amountMatches = amountInput.trim() !== '' && Number(amountInput.replace(/,/g, '')) === Number(amount)

  const phoneBtn = (
    <a
      href={hotline ? `tel:${hotline.phone}` : undefined}
      className="flex w-full items-center justify-center gap-2 rounded-xl bg-bank-navy py-3 text-sm font-bold text-white"
    >
      <Phone size={16} />
      撥打官方客服{hotline ? ` ${hotline.phone}` : ''}
      <span className="rounded bg-white/20 px-1.5 text-[10px] font-normal">示範資料</span>
    </a>
  )

  const backHome = (
    <button type="button" onClick={onClose} className="w-full rounded-xl bg-bank-navy py-3 text-sm font-bold text-white">
      回到首頁
    </button>
  )

  return (
    <Sheet onBack={stage === 'confirm' && !loading ? () => setStage('cooldown') : undefined}>
      <div key={stage} className="space-y-3 animate-step-in">
        {stage === 'result' && (
          <>
            <div className={`rounded-xl border p-3 ${tone}`}>
              <div className="flex items-center gap-2 text-base font-bold">
                <ShieldAlert size={20} />
                已為你暫停這筆轉帳
              </div>
              {result.conclusion && <p className="mt-1.5 text-sm text-slate-800">{result.conclusion}</p>}
            </div>
            {(groups.suspicions.length > 0 || groups.chosen || groups.checks.length > 0) && (
              <div className="space-y-3 text-sm">
                {groups.suspicions.length > 0 && (
                  <section>
                    <h3 className="mb-1 text-xs font-semibold text-slate-500">我們發現的疑點</h3>
                    <ul className="space-y-1.5">
                      {groups.suspicions.map((e, i) => (
                        <li key={i} className="flex items-start gap-2">
                          <TriangleAlert size={16} className="mt-0.5 shrink-0 text-block" />
                          <span>{e}</span>
                        </li>
                      ))}
                    </ul>
                  </section>
                )}
                {(groups.chosen || groups.checks.length > 0) && (
                  <section>
                    <h3 className="mb-1 text-xs font-semibold text-slate-500">查核結果</h3>
                    <ul className="space-y-1.5">
                      {groups.chosen && (
                        <li className="flex items-start gap-2">
                          <MessageSquareQuote size={16} className="mt-0.5 shrink-0 text-slate-500" />
                          <span>{groups.chosen}</span>
                        </li>
                      )}
                      {groups.checks.map((e, i) => (
                        <li key={i} className="flex items-start gap-2">
                          <Search size={16} className="mt-0.5 shrink-0 text-slate-500" />
                          <span>{e}</span>
                        </li>
                      ))}
                    </ul>
                  </section>
                )}
              </div>
            )}
            {result.knowledge && (
              <div className="rounded-xl border border-bank-teal/30 bg-bank-teal/10 p-3">
                <h3 className="mb-1 text-xs font-semibold text-bank-navy">流程常識</h3>
                <p className="text-sm text-slate-800">{result.knowledge}</p>
              </div>
            )}
            <div className="space-y-2">
              {phoneBtn}
              <button
                type="button"
                disabled={loading}
                onClick={() => act('postpone', undefined, () => { setRemaining(COOLDOWN_SECONDS); setSkipped(false); setStage('cooldown') })}
                className={BTN + ' text-center'}
              >
                延後 30 分鐘再轉
              </button>
              <button type="button" disabled={loading} onClick={() => act('cancel', undefined, () => setStage('cancelled'))} className={BTN + ' text-center'}>
                取消轉帳
              </button>
            </div>
          </>
        )}

        {stage === 'cooldown' && (
          <>
            <div className="rounded-xl border border-review/40 bg-review/10 p-4 text-center">
              <div className="flex items-center justify-center gap-1.5 text-sm font-bold text-review">
                <Timer size={16} />
                冷靜期
              </div>
              <p data-testid="cooldown-timer" className="mt-1 text-4xl font-bold tabular-nums text-slate-900">{mmss(remaining)}</p>
              <p className="mt-1 text-xs text-slate-600">{cooldownOver ? '冷靜期已結束' : '這筆轉帳已暫停，款項未轉出'}</p>
            </div>
            <div className="rounded-xl border border-slate-200 p-3">
              <h3 className="mb-2 text-sm font-bold text-bank-navy">這段時間建議你做三件事</h3>
              <ol className="space-y-2 text-sm text-slate-800">
                <li className="flex items-start gap-2"><PhoneOff size={16} className="mt-0.5 shrink-0 text-bank-teal" />掛斷電話，不要再依對方指示操作</li>
                <li className="flex items-start gap-2"><Phone size={16} className="mt-0.5 shrink-0 text-bank-teal" />撥打系統帶出的官方客服，確認實際狀況</li>
                <li className="flex items-start gap-2"><Users size={16} className="mt-0.5 shrink-0 text-bank-teal" />問問家人或朋友，聽聽第二個意見</li>
              </ol>
            </div>
            {phoneBtn}
            {!cooldownOver ? (
              <button
                type="button"
                onClick={() => { setRemaining(0); setSkipped(true) }}
                className="w-full text-center text-[11px] text-slate-400 underline"
              >
                快轉冷靜期（示範用）
              </button>
            ) : (
              <button type="button" onClick={() => setStage('confirm')} className={BTN + ' text-center'}>
                仍要轉帳
              </button>
            )}
            <button type="button" disabled={loading} onClick={() => act('cancel', undefined, () => setStage('cancelled'))} className={BTN + ' text-center'}>
              取消轉帳
            </button>
          </>
        )}

        {stage === 'confirm' && (
          <>
            <div className="rounded-xl border border-block/40 bg-block/10 p-3">
              <h3 className="mb-1 text-sm font-bold text-block">仍要轉帳前，請再確認</h3>
              <p className="text-xs text-slate-700">系統先前發現的矛盾：</p>
              <ul className="mt-1.5 space-y-1 text-sm text-slate-800">
                {(result.evidence || []).map((e, i) => (
                  <li key={i} className="flex items-start gap-2"><X size={14} className="mt-0.5 shrink-0 text-block" />{e}</li>
                ))}
                {result.knowledge && <li className="mt-1 rounded bg-white/70 p-2 text-xs">{result.knowledge}</li>}
              </ul>
            </div>
            <label className="flex items-start gap-2 text-sm text-slate-800">
              <input type="checkbox" checked={statement} onChange={(e) => setStatement(e.target.checked)} className="mt-1" />
              我確認這筆轉帳不是依照他人電話或訊息指示
            </label>
            <div>
              <label className="mb-1 block text-xs text-slate-600" htmlFor="confirm-amount">請重新輸入轉帳金額以確認</label>
              <input
                id="confirm-amount"
                inputMode="numeric"
                value={amountInput}
                onChange={(e) => setAmountInput(e.target.value)}
                placeholder={fmtAmount(amount)}
                className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm tabular-nums"
              />
            </div>
            <button
              type="button"
              disabled={loading || !statement || !amountMatches}
              onClick={() =>
                act(
                  'override',
                  { demo_skip_wait: skipped || cooldownOver, confirm_statement: true, confirm_amount: Number(amountInput.replace(/,/g, '')) },
                  (res) => {
                    if (!res.manual_review) onExecuted?.()
                    setStage(res.manual_review ? 'manual' : 'done')
                  },
                )
              }
              className="w-full rounded-xl bg-block py-3 text-sm font-bold text-white disabled:opacity-40"
            >
              {loading ? '處理中…' : '確認轉帳'}
            </button>
          </>
        )}

        {stage === 'done' && (
          <>
            <div className="rounded-xl border border-allow/40 bg-allow/10 p-4 text-center">
              <Check size={28} className="mx-auto text-allow" />
              <p className="mt-1 text-sm font-bold text-slate-900">已依你的決定完成轉帳，本次紀錄已保存</p>
            </div>
            {backHome}
          </>
        )}

        {stage === 'manual' && (
          <>
            <div className="rounded-xl border border-review/40 bg-review/10 p-4 text-center">
              <Phone size={28} className="mx-auto text-review" />
              <p className="mt-1 text-sm font-bold text-slate-900">這筆金額較高，行員將在 10 分鐘內致電關懷確認</p>
              <p className="mt-1 text-xs text-slate-600">轉帳尚未執行，決定已寫入 Audit Log（模擬轉人工）</p>
            </div>
            {backHome}
          </>
        )}

        {stage === 'cancelled' && (
          <>
            <p className="text-sm text-slate-800">已取消轉帳，未轉出任何款項。</p>
            {backHome}
          </>
        )}
        {error && <p role="alert" className="text-sm text-block">{error}</p>}
      </div>
    </Sheet>
  )
}
