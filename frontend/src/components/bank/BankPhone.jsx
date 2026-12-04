import { useEffect, useState } from 'react'
import { Shield, Phone, MessageCircle, Signal, Wifi, BatteryFull, PhoneOff } from 'lucide-react'

const W = 390
const H = 844

// 舞台模式（規格 6.4）：手機高度為舞台區（視窗高 − 頂列 56px）的 92%，依高度等比放大；寬度不超過左欄
function useScale() {
  const calc = () => {
    const byHeight = ((window.innerHeight - 56) * 0.92) / H
    const byWidth = (window.innerWidth * 0.4 - 16) / W
    return Math.max(0.5, Math.min(byHeight, byWidth, 2))
  }
  const [scale, setScale] = useState(calc)
  useEffect(() => {
    const onResize = () => setScale(calc())
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])
  return scale
}

export function BankLogo({ size = 28 }) {
  return (
    <span
      className="inline-flex items-center justify-center rounded-lg text-bank-navy"
      style={{ width: size, height: size }}
    >
      <Shield size={size * 0.6} />
    </span>
  )
}

// 手機系統層級通話列（位於狀態列下方，不屬於銀行 App）
function CallBar({ caller }) {
  const [sec, setSec] = useState(192) // 03:12
  useEffect(() => {
    const t = setInterval(() => setSec((s) => s + 1), 1000)
    return () => clearInterval(t)
  }, [])
  const mm = String(Math.floor(sec / 60)).padStart(2, '0')
  const ss = String(sec % 60).padStart(2, '0')
  return (
    <div data-testid="system-call-bar" className="flex h-[30px] items-center justify-center gap-1.5 bg-accent text-[14px] font-medium text-white">
      <Phone size={12} />
      <span>通話中 {mm}:{ss}・{caller}</span>
    </div>
  )
}

function EndedBar() {
  return (
    <div data-testid="call-ended-pill" className="flex h-[30px] items-center justify-center gap-1.5 bg-ink-400 text-[14px] font-medium text-white">
      <PhoneOff size={12} />
      <span>通話已結束</span>
    </div>
  )
}

// 系統通知橫幅（LINE／社群情境）
function NotifBanner({ label, name }) {
  return (
    <div
      data-testid="system-notif-banner"
      className="pointer-events-none absolute inset-x-3 top-[52px] z-40 flex items-center gap-2 rounded-[20px] bg-white/95 px-3 py-2 text-[16px] shadow-lg ring-1 ring-black/5"
    >
      <MessageCircle size={16} className={`shrink-0 ${String(label).includes('LINE') ? 'text-[#06C755]' : 'text-accent'}`} />
      <span className="font-semibold text-ink-900">{label}</span>
      <span className="truncate text-ink-600">{name}</span>
    </div>
  )
}

// 手機外框 390×844：圓角、狀態列（14:32）、系統通話列／通知橫幅
export default function BankPhone({ channel, callEnded, time = '14:32', children }) {
  const scale = useScale()
  return (
    <div style={{ width: W * scale, height: H * scale }} className="shrink-0">
      <div
        style={{ width: W, height: H, transform: `scale(${scale})`, transformOrigin: 'top left' }}
        className="relative overflow-hidden rounded-[48px] border-[8px] border-line bg-white shadow-2xl"
      >
        <div className="absolute inset-x-0 top-0 z-30 flex h-[50px] items-center justify-between px-7 text-[13px] font-semibold text-ink-900">
          <span>{time}</span>
          <span className="flex items-center gap-1">
            <Signal size={13} />
            <Wifi size={13} />
            <BatteryFull size={16} />
          </span>
        </div>
        {channel && channel.type !== 'call' && <NotifBanner label={channel.label} name={channel.name} />}
        <div className="absolute inset-0 flex flex-col pt-[50px] bg-white">
          {channel?.type === 'call' && (callEnded ? <EndedBar /> : <CallBar caller={channel.name} />)}
          <div className="relative flex min-h-0 flex-1 flex-col bg-stage-bg">{children}</div>
        </div>
        <span className="pointer-events-none absolute bottom-1 right-4 z-30 text-[10px] text-ink-400">示範資料</span>
      </div>
    </div>
  )
}
