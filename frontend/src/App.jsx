import { useEffect, useRef, useState } from 'react'
import { Shield, RotateCcw, Settings, LayoutGrid } from 'lucide-react'
import api from './api'
import TransferPage from './pages/TransferPage'
import AgentPage, { SHOPPING_SCENARIOS } from './pages/AgentPage'
import { SCENARIOS } from './components/bank/scenarios.js'
import DashboardPage from './pages/DashboardPage'
import ConclusionPage from './pages/ConclusionPage'

const TABS = [
  { key: 'transfer', label: '第一幕 人' },
  { key: 'agent', label: '第二幕 AI 助理' },
  { key: 'conclusion', label: '結論' },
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
  let dot = 'bg-ink-400'
  let text = '連線中…'
  if (error) {
    dot = 'bg-block'
    text = '後端未連線'
  } else if (health) {
    const bedrock = health.llm_mode === 'bedrock'
    dot = bedrock ? 'bg-allow' : 'bg-ink-400'
    text = bedrock ? `${modelDisplayName(health.model_id)} · Bedrock` : '備援模式'
  }
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap rounded-full border border-line bg-stage-bg px-3 py-1 text-xs text-ink-600">
      <span className={`h-2 w-2 rounded-full ${dot}`} />
      {text}
    </span>
  )
}

function SettingsMenu({ showHints, onChange, mode, onMode, health, error }) {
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
        className="inline-flex h-8 w-8 items-center justify-center rounded border border-line text-ink-600 hover:bg-stage-bg"
      >
        <Settings size={16} />
      </button>
      {open && (
        <div role="menu" className="absolute right-0 top-10 z-50 w-64 space-y-2 rounded-card border border-line bg-card-bg p-3 shadow-card">
          <div>
            <div className="mb-1 text-xs text-ink-400">LLM 連線狀態</div>
            <LlmPill health={health} error={error} />
          </div>
          <label className="flex cursor-pointer items-center gap-2 rounded px-1 py-1.5 text-sm text-ink-600 hover:bg-stage-bg">
            <input type="checkbox" checked={mode === 'free'} onChange={(e) => onMode(e.target.checked ? 'free' : 'theater')} />
            <span>自由操作</span>
          </label>
          <label className="flex cursor-pointer items-center gap-2 rounded px-1 py-1.5 text-sm text-ink-600 hover:bg-stage-bg">
            <input type="checkbox" checked={showHints} onChange={(e) => onChange(e.target.checked)} />
            <span>講稿提示</span>
            <span className="ml-auto rounded bg-stage-bg px-1.5 py-0.5 text-[10px] text-ink-400">簡報者用</span>
          </label>
        </div>
      )}
    </div>
  )
}

function ScenarioMenu({ page, mode, onPick }) {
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

  if (page !== 'transfer' && !(page === 'agent' && mode === 'free')) return null
  const items = page === 'transfer' ? SCENARIOS : SHOPPING_SCENARIOS

  return (
    <div ref={ref} className="relative">
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="inline-flex items-center gap-1 rounded border border-line px-3 py-1.5 text-sm text-ink-600 hover:bg-stage-bg"
      >
        <LayoutGrid size={14} />
        情境 ▾
      </button>
      {open && (
        <div
          role="menu"
          className={
            'absolute right-0 top-10 z-50 grid gap-3 rounded-card border border-line bg-card-bg p-4 shadow-card ' +
            (page === 'transfer' ? 'w-[720px] grid-cols-3' : 'w-[360px] grid-cols-1')
          }
        >
          {items.map((s) => (
            <button
              key={s.key}
              type="button"
              role="menuitem"
              onClick={() => {
                onPick(s.key)
                setOpen(false)
              }}
              className="rounded-btn border border-line p-3 text-left hover:border-bank-teal hover:bg-stage-bg"
            >
              <div className="text-base font-medium text-ink-900">{s.label}</div>
              {s.story && <div className="mt-1 line-clamp-3 text-xs text-ink-600">{s.story}</div>}
            </button>
          ))}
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
  const [pickRequest, setPickRequest] = useState(null) // 頂列「情境」選單的選取：{ key, n }

  function switchPage(next) {
    setPage(next)
    setPickRequest(null)
  }
  function pickScenario(key) {
    setPickRequest((p) => ({ key, n: (p?.n || 0) + 1 }))
  }

  function switchMode(next) {
    if (next === mode) return
    setMode(next)
    setModeKey((k) => k + 1) // 重新掛載頁面，清空手機與幕後面板
    setPickRequest(null)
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
    <div className="flex h-screen flex-col bg-stage-bg">
      <header className="flex h-14 shrink-0 items-center border-b border-line bg-card-bg px-4">
        <div className="flex w-1/4 items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-bank-navy text-white">
            <Shield size={18} />
          </span>
          <div className="text-base font-bold leading-tight text-ink-900">IntentGuard</div>
        </div>
        <nav className="flex flex-1 justify-center">
          <div role="tablist" aria-label="幕切換" className="inline-flex rounded-btn border border-line bg-stage-bg p-0.5">
            {TABS.map((t) => (
              <button
                key={t.key}
                type="button"
                role="tab"
                aria-selected={page === t.key}
                onClick={() => switchPage(t.key)}
                className={
                  'rounded-[10px] px-4 py-1.5 text-sm font-medium ' +
                  (page === t.key ? 'bg-bank-navy text-white' : 'text-ink-600 hover:bg-line')
                }
              >
                {t.label}
              </button>
            ))}
          </div>
        </nav>
        <div className="flex w-1/4 items-center justify-end gap-2">
          <ScenarioMenu page={page} mode={mode} onPick={pickScenario} />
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
              <button type="button" onClick={() => setConfirming(false)} className="rounded border border-line px-2 py-1">
                取消
              </button>
            </span>
          ) : (
            <button
              type="button"
              onClick={() => setConfirming(true)}
              className="inline-flex items-center gap-1 rounded border border-line px-2 py-1.5 text-sm text-ink-600 hover:bg-stage-bg"
            >
              <RotateCcw size={14} />
              重設
            </button>
          )}
          <SettingsMenu
            showHints={showHints}
            onChange={setShowHints}
            mode={mode}
            onMode={switchMode}
            health={health}
            error={healthError}
          />
        </div>
      </header>
      <main key={`${resetKey}-${modeKey}`} className="flex min-h-0 flex-1 flex-col overflow-auto">
        {page === 'transfer' && <TransferPage mode={mode} showHints={showHints} pickRequest={pickRequest} />}
        {page === 'agent' && <AgentPage mode={mode} showHints={showHints} pickRequest={pickRequest} />}
        {page === 'conclusion' && <ConclusionPage onOpenReport={() => switchPage('dashboard')} />}
        {page === 'dashboard' && <DashboardPage />}
      </main>
    </div>
  )
}
