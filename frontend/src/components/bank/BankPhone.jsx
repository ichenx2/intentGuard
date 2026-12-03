import { useEffect, useState } from 'react'
import { Shield, Phone, MessageCircle, Signal, Wifi, BatteryFull, PhoneOff } from 'lucide-react'

const W = 390
const H = 844

// 依可用高度縮放，確保 1280×800 也能完整顯示整支手機
function useScale() {
  const calc = () => Math.min(1, Math.max(0.5, (window.innerHeight - 56 - 56 - 24) / H))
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
      className="inline-flex items-center justify-center rounded-lg bg-bank-teal text-white"
      style={{ width: size, height: size }}
    >
      <Shield size={size * 0.6} />
    </span>
  )
}

function CallPill({ caller }) {
  const [sec, setSec] = useState(192) // 03:12
  useEffect(() => {
    const t = setInterval(() => setSec((s) => s + 1), 1000)
    return () => clearInterval(t)
  }, [])
  const mm = String(Math.floor(sec / 60)).padStart(2, '0')
  const ss = String(sec % 60).padStart(2, '0')
  return (
    <div className="flex h-[30px] items-center gap-1.5 rounded-full bg-black px-3 text-[11px] text-white">
      <Phone size={11} className="text-green-400" />
      <span className="text-green-400">通話中 {mm}:{ss}</span>
      <span className="text-white/80">{caller}</span>
    </div>
  )
}

function EndedPill() {
  return (
    <div data-testid="call-ended-pill" className="flex h-[30px] items-center gap-1.5 rounded-full bg-slate-600 px-3 text-[11px] text-white">
      <PhoneOff size={11} className="text-slate-300" />
      <span>通話已結束</span>
    </div>
  )
}

function MsgPill({ label, name }) {
  return (
    <div className="flex h-[30px] items-center gap-1.5 rounded-full bg-black px-3 text-[11px] text-white">
      <MessageCircle size={11} className="text-green-400" />
      <span className="text-green-400">{label}</span>
      <span className="text-white/80">{name}</span>
    </div>
  )
}

// 手機外框 390×844：圓角、動態島、狀態列（14:32）
export default function BankPhone({ channel, callEnded, children }) {
  const scale = useScale()
  return (
    <div style={{ width: W * scale, height: H * scale }} className="shrink-0">
      <div
        style={{ width: W, height: H, transform: `scale(${scale})`, transformOrigin: 'top left' }}
        className="relative overflow-hidden rounded-[48px] border-[8px] border-slate-900 bg-white shadow-2xl"
      >
        <div className="absolute inset-x-0 top-0 z-30 flex h-[50px] items-center justify-between px-7 text-[13px] font-semibold text-white">
          <span>14:32</span>
          <span className="flex items-center gap-1">
            <Signal size={13} />
            <Wifi size={13} />
            <BatteryFull size={16} />
          </span>
        </div>
        <div className="absolute left-1/2 top-2 z-40 -translate-x-1/2">
          {channel && callEnded ? (
            <EndedPill />
          ) : channel?.type === 'call' ? (
            <CallPill caller={channel.name} />
          ) : channel ? (
            <MsgPill label={channel.label} name={channel.name} />
          ) : (
            <div className="h-[28px] w-[110px] rounded-full bg-black" />
          )}
        </div>
        <div className="absolute inset-0 flex flex-col pt-[50px] bg-bank-navy">
          <div className="relative flex min-h-0 flex-1 flex-col bg-slate-50">{children}</div>
        </div>
        <span className="pointer-events-none absolute bottom-1 right-4 z-30 text-[10px] text-slate-400">示範資料</span>
      </div>
    </div>
  )
}
