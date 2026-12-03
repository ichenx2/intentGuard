import { useState } from 'react'
import api from '../api.js'
import SplitLayout from '../components/SplitLayout.jsx'
import ScenarioBar from '../components/ScenarioBar.jsx'
import BankPhone from '../components/bank/BankPhone.jsx'
import { HomeScreen, TransferScreen, ConfirmScreen, SuccessScreen } from '../components/bank/Screens.jsx'
import { ContextSheet, ResultSheet } from '../components/bank/GuardSheet.jsx'
import Notification from '../components/bank/Notification.jsx'
import TransferExplainer from '../components/TransferExplainer.jsx'
import { SCENARIOS, parseChannel, INITIAL_BALANCE, NON_DESIGNATED_LIMIT, isDesignated } from '../components/bank/scenarios.js'

const USER_ID = 'lin_xiaomei'
const EMPTY_FORM = { account: '', name: '', amount: '', memo: '', scenario: 'scenario_2', caller: undefined }

export default function TransferPage({ mode = 'theater', showHints = false }) {
  const [screen, setScreen] = useState('home') // home | transfer | confirm | success
  const [form, setForm] = useState(EMPTY_FORM)
  const [picked, setPicked] = useState(mode === 'theater' ? 'investment' : '')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [first, setFirst] = useState(null) // 第一層回應（含 trace，供 9.4 幕後面板使用）
  const [context, setContext] = useState(null)
  const [result, setResult] = useState(null)
  const [serial, setSerial] = useState('')
  const [final, setFinal] = useState(null) // 最終回應（含 claim／decision trace）
  const [calls, setCalls] = useState([])
  const [reqSnap, setReqSnap] = useState(null)
  const [userAction, setUserAction] = useState(null) // 使用者最終決定（final_decision trace 步驟）
  const [pickedPurpose, setPickedPurpose] = useState(null) // 使用者在第二層選的目的 key
  const [claimText, setClaimText] = useState(null) // 使用者所選說法的 option_text
  const [callEnded, setCallEnded] = useState(false) // 進入冷靜期後系統通話列顯示「通話已結束」
  const [ctxSnap, setCtxSnap] = useState(null) // 保留第二層回應，畫面關閉 sheet 後面板仍可顯示

  const [noticeOpen, setNoticeOpen] = useState(false) // 通知是否展開全文
  const [noticeGone, setNoticeGone] = useState(false) // 通知已收起
  const [clipboard, setClipboard] = useState('') // 使用者複製的帳號
  const [clipAsked, setClipAsked] = useState(false) // 剪貼簿提示已處理（帶入或不用）
  // 示範帳務：成功轉出後扣減餘額、非約定轉帳剩餘額度，並加入最近交易（重置 Demo 時頁面重新掛載而恢復）
  const [balance, setBalance] = useState(INITIAL_BALANCE)
  const [limitLeft, setLimitLeft] = useState(NON_DESIGNATED_LIMIT)
  const [recentNew, setRecentNew] = useState([])
  function recordTransfer() {
    const amt = Number(form.amount)
    if (!Number.isFinite(amt) || amt <= 0) return
    setBalance((b) => b - amt)
    if (!isDesignated(form.account)) setLimitLeft((l) => l - amt)
    setRecentNew((r) => [{ name: form.name || form.account, date: '12/05', amount: amt, memo: form.memo || '轉帳' }, ...r])
  }
  const logCall = (method, path, status) => setCalls((c) => [...c, { method, path, status }])

  const scenario = SCENARIOS.find((s) => s.key === picked)

  function clearFlow() {
    setError('')
    setFirst(null)
    setContext(null)
    setResult(null)
    setFinal(null)
    setCalls([])
    setReqSnap(null)
    setCtxSnap(null)
    setPickedPurpose(null)
    setClaimText(null)
    setUserAction(null)
    setCallEnded(false)
  }

  function resetClipboard() {
    setNoticeOpen(false)
    setNoticeGone(false)
    setClipboard('')
    setClipAsked(false)
  }
  function copyAccount() {
    const acct = scenario?.account || ''
    setClipboard(acct)
    setClipAsked(false)
    try {
      navigator.clipboard?.writeText(acct)?.catch(() => {})
    } catch {
      /* 無剪貼簿權限時仍以內部狀態模擬 */
    }
    setNoticeOpen(false)
    setNoticeGone(true)
  }
  function handleSelect(s) {
    clearFlow()
    resetClipboard()
    setPicked(s.key)
    if (mode === 'theater') {
      // 情境劇場：只佈置情境，手機停在首頁、不預填表單
      setForm(EMPTY_FORM)
      setScreen('home')
      return
    }
    setForm({ account: s.account, name: s.name, amount: String(s.amount), memo: '', scenario: s.scenario, caller: s.caller })
    setScreen('confirm') // 自動填好並停在確認頁
  }

  function goHome() {
    clearFlow()
    resetClipboard()
    setPicked('')
    setForm(EMPTY_FORM)
    setScreen('home')
  }

  const baseRequest = {
    source: 'human',
    user_id: USER_ID,
    payee_account: form.account.trim(),
    payee_name: form.name.trim() || null,
    amount: Number(form.amount),
    currency: 'TWD',
    scenario: form.scenario,
  }

  function succeed(id) {
    recordTransfer()
    setSerial(`TX20261205${String(id).padStart(6, '0')}`)
    setContext(null)
    setResult(null)
    setScreen('success')
  }

  async function confirm() {
    clearFlow()
    setLoading(true)
    let step = '/transaction/verify'
    try {
      setReqSnap(baseRequest)
      const res = await api.verify(baseRequest)
      logCall('POST', step, 200)
      setFirst(res)
      if (res.next_step === 'context_required') {
        step = '/context/analyze'
        const ctx = await api.analyzeContext(res.verification_id)
        logCall('POST', step, 200)
        setContext(ctx)
        setCtxSnap(ctx)
      } else if (res.decision === 'allow') {
        succeed(res.verification_id) // 靜默放行：不出現任何 IntentGuard 畫面
      } else {
        setResult(res)
      }
    } catch (err) {
      logCall('POST', step, err?.status ?? 0)
      setError(err?.message || '驗證失敗，請稍後再試')
    } finally {
      setLoading(false)
    }
  }

  function onContextResult(res, purposeKey, claimText) {
    setFinal(res)
    setClaimText(claimText || null)
    setPickedPurpose(purposeKey || null)
    if (res.decision === 'allow') succeed(res.verification_id)
    else {
      setContext(null)
      setResult(res)
    }
  }

  return (
    <>
      <SplitLayout
        left={
          <BankPhone callEnded={callEnded} channel={scenario && screen !== 'success' && (mode === 'theater' || screen !== 'home') ? parseChannel(scenario.channel) : null}>
            {screen === 'home' && <HomeScreen balance={balance} recentNew={recentNew} onTransfer={() => setScreen('transfer')} />}
            {mode === 'theater' && screen === 'home' && scenario?.notice && !noticeGone && (
              <Notification
                key={scenario.key}
                notice={scenario.notice}
                expanded={noticeOpen}
                onOpen={() => setNoticeOpen(true)}
                onCopy={copyAccount}
                onClose={() => {
                  setNoticeOpen(false)
                  setNoticeGone(true)
                }}
              />
            )}
            {screen === 'transfer' && (
              <TransferScreen balance={balance} form={form} setForm={setForm} onBack={goHome} onNext={() => setScreen('confirm')} />
            )}
            {screen === 'transfer' && clipboard && !clipAsked && !form.account && (
              <div className="absolute inset-0 z-30 flex items-center justify-center bg-black/40 px-6">
                <div data-testid="clipboard-prompt" className="w-full rounded-2xl bg-white p-4 text-center shadow-xl">
                  <p className="text-[14px] leading-relaxed text-slate-900">偵測到剪貼簿中的帳號 {clipboard}，是否帶入？</p>
                  <div className="mt-4 flex gap-2">
                    <button type="button" onClick={() => setClipAsked(true)} className="flex-1 rounded-lg border border-slate-300 py-2 text-[13px] text-slate-700">
                      不用
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setForm((f) => ({ ...f, account: clipboard, scenario: scenario?.scenario || f.scenario, caller: scenario?.caller }))
                        setClipAsked(true)
                      }}
                      className="flex-1 rounded-lg bg-bank-navy py-2 text-[13px] font-medium text-white"
                    >
                      帶入
                    </button>
                  </div>
                </div>
              </div>
            )}
            {screen === 'confirm' && (
              <ConfirmScreen
                limitLeft={limitLeft}
                form={form}
                loading={loading}
                error={error}
                onBack={() => setScreen('transfer')}
                onConfirm={confirm}
              />
            )}
            {screen === 'success' && <SuccessScreen form={form} serial={serial} onDone={goHome} />}
            {context && (
              <ContextSheet context={context} first={first} baseRequest={baseRequest} onResult={onContextResult} onCall={logCall} />
            )}
            {result && <ResultSheet
                result={result}
                amount={baseRequest.amount}
                claimText={claimText}
                onClose={goHome}
                onCall={logCall}
                onCooldown={() => setCallEnded(true)}
                onExecuted={recordTransfer}
                onFinal={(r) => setUserAction(r?.trace?.find((t) => t.step === 'final_decision') || null)}
              />}
          </BankPhone>
        }
        right={
          <TransferExplainer
            mode={mode}
            showHints={showHints}
            scenario={mode === 'theater' ? scenario : undefined}
            loading={loading}
            first={first}
            context={ctxSnap}
            final={final}
            calls={calls}
            request={reqSnap}
            userAction={userAction}
            purposeKey={pickedPurpose}
          />
        }
      />
      {mode === 'theater' && <ScenarioBar scenarios={SCENARIOS} value={picked} onSelect={handleSelect} disabled={loading} />}
    </>
  )
}
