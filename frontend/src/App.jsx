import { useEffect, useRef, useState } from 'react'
import { Shield, RotateCcw, Settings } from 'lucide-react'
import api from './api'
import TransferPage from './pages/TransferPage'
import AgentPage from './pages/AgentPage'
import DashboardPage from './pages/DashboardPage'

const TABS = [
  { key: 'transfer', label: '轉帳防護' },
  { key: 'agent', label: 'Agent 付款' },
  { key: 'dashboard', label: '評審儀表板' },
]

function modelDisplayName(modelId) {
  const id = String(modelId || '').toLowerCase()
  const m = id.match(/claude-(sonnet|opus|haiku)-(\d+)(?:-(\d+))?/)
  if (!m) return 'Claude Sonnet 5.5'
  const family = m[1][0].toUpperCase() + m[1].slice(1)
  const ver = m[3] && m[3].length <= 2 ? `${m[2]}.${m[3]}` : m[2]
  return `Claude ${family} ${ver}`
}

function LlmPill({ health, error }) {
  let dot = 'bg-slate-400'
  let text = '連線中…'
  if (error) {
    dot = 'bg-block'
    text = '後端未連線'
  } else if (health) {
    const bedrock = health.llm_mode === 'bedrock'
    dot = bedrock ? 'bg-allow' : 'bg-slate-400'
    text = bedrock ? `${modelDisplayName(health.model_id)} · Bedrock` : '備援模式'
  }
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs text-slate-700">
      <span className={`h-2 w-2 rounded-full ${dot}`} />
      {text}
    </span>
  )
}

function SettingsMenu({ showHints, onChange }) {
  const [open, setOpen] = useState(false)
  const ref = useRef(null)

  useEffect(() => {
    if (!open) return undefined
    const onDown = (e) => {
      if (ref.current && !ref.current.contains(e.target)) setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    return () => document.removeEventListener('mousedown', onDown)
  }, [open])

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        aria-label="設定"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="inline-flex h-7 w-7 items-center justify-center rounded border border-slate-300 text-slate-600 hover:bg-slate-100"
      >
        <Settings size={14} />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 top-9 z-50 w-56 rounded-lg border border-slate-200 bg-white p-2 shadow-lg">
          <label className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 text-sm text-slate-700 hover:bg-slate-50">
            <input type="checkbox" checked={showHints} onChange={(e) => onChange(e.target.checked)} />
            <span>講稿提示</span>
            <span className="ml-auto rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">簡報者用</span>
          </label>
        </div>
      )}
    </div>
  )
}

export default function App() {
  const [page, setPage] = useState('transfer')
  const [health, setHealth] = useState(null)
  const [healthError, setHealthError] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [resetting, setResetting] = useState(false)
  const [resetKey, setResetKey] = useState(0)
  const [resetError, setResetError] = useState('')
  const [mode, setMode] = useState('theater') // 'theater' | 'free'
  const [modeKey, setModeKey] = useState(0)
  const [showHints, setShowHints] = useState(false) // 講稿提示，預設關閉

  function switchMode(next) {
    if (next === mode) return
    setMode(next)
    setModeKey((k) => k + 1) // 重新掛載頁面，清空手機與幕後面板
  }

  useEffect(() => {
    let cancelled = false
    api
      .health()
      .then((d) => !cancelled && setHealth(d))
      .catch(() => !cancelled && setHealthError(true))
    return () => {
      cancelled = true
    }
  }, [])

  async function doReset() {
    setResetting(true)
    setResetError('')
    try {
      await api.resetDemo()
      setResetKey((k) => k + 1) // 重新掛載頁面以清空畫面狀態
      setConfirming(false)
    } catch (e) {
      setResetError(e.message || '重置失敗')
    } finally {
      setResetting(false)
    }
  }

  return (
    <div className="flex h-screen flex-col bg-slate-100">
      <header className="flex h-14 shrink-0 items-center border-b border-slate-200 bg-white px-4">
        <div className="flex w-1/4 items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-bank-navy text-white">
            <Shield size={18} />
          </span>
          <div className="leading-tight">
            <div className="text-base font-bold text-bank-navy">IntentGuard</div>
            <div className="text-[11px] text-slate-500">付款意圖驗證層</div>
          </div>
        </div>
        <nav className="flex flex-1 justify-center gap-1">
          {TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              onClick={() => setPage(t.key)}
              className={
                'rounded-md px-4 py-1.5 text-sm font-medium ' +
                (page === t.key ? 'bg-bank-navy text-white' : 'text-slate-600 hover:bg-slate-100')
              }
            >
              {t.label}
            </button>
          ))}
        </nav>
        <div className="flex w-1/4 items-center justify-end gap-2">
          <LlmPill health={health} error={healthError} />
          <SettingsMenu showHints={showHints} onChange={setShowHints} />
          {confirming ? (
            <span className="flex items-center gap-1 text-xs">
              {resetError && <span className="text-block">{resetError}</span>}
              <button
                type="button"
                disabled={resetting}
                onClick={doReset}
                className="rounded bg-block px-2 py-1 text-white disabled:opacity-50"
              >
                {resetting ? '重置中…' : '確定重置'}
              </button>
              <button type="button" onClick={() => setConfirming(false)} className="rounded border border-slate-300 px-2 py-1">
                取消
              </button>
            </span>
          ) : (
            <button
              type="button"
              onClick={() => setConfirming(true)}
              className="inline-flex items-center gap-1 rounded border border-slate-300 px-2 py-1 text-xs text-slate-700 hover:bg-slate-100"
            >
              <RotateCcw size={12} />
              重置 Demo
            </button>
          )}
        </div>
      </header>
      {(page === 'transfer' || page === 'agent') && (
        <div className="flex shrink-0 justify-center border-b border-slate-200 bg-white py-1.5">
          <div role="tablist" aria-label="模式切換" className="inline-flex rounded-full border border-slate-300 bg-slate-50 p-0.5 text-xs">
            {[
              { key: 'theater', label: '情境劇場' },
              { key: 'free', label: '自由操作' },
            ].map((m) => (
              <button
                key={m.key}
                type="button"
                role="tab"
                aria-selected={mode === m.key}
                onClick={() => switchMode(m.key)}
                className={
                  'rounded-full px-4 py-1 font-medium ' +
                  (mode === m.key ? 'bg-bank-navy text-white' : 'text-slate-600 hover:bg-slate-200')
                }
              >
                {m.label}
              </button>
            ))}
          </div>
        </div>
      )}
      <main key={`${resetKey}-${modeKey}`} className="flex min-h-0 flex-1 flex-col overflow-auto">
        {page === 'transfer' && <TransferPage mode={mode} showHints={showHints} />}
        {page === 'agent' && <AgentPage mode={mode} showHints={showHints} />}
        {page === 'dashboard' && <DashboardPage />}
      </main>
    </div>
  )
}
