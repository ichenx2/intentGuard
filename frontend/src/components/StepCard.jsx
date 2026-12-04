import { useEffect, useRef } from 'react'
import { Loader2, Check } from 'lucide-react'

// status: idle | running | allow | review | block | done
const RING = {
  idle: 'border-transparent bg-stage-bg text-ink-400',
  running: 'border-transparent bg-white shadow-card',
  done: 'border-transparent bg-white shadow-card',
  allow: 'border-transparent bg-white shadow-card',
  review: 'border-transparent bg-white shadow-card',
  block: 'border-transparent bg-white shadow-card',
}
const DOT = {
  idle: 'bg-ink-400',
  running: 'bg-ink-400',
  done: 'bg-bank-teal',
  allow: 'bg-allow',
  review: 'bg-review',
  block: 'bg-block',
}

export default function StepCard({ index, title, status = 'idle', hint, showHint = true, children }) {
  const active = status !== 'idle'
  const ref = useRef(null)
  const prev = useRef(status)
  useEffect(() => {
    // idle -> 非 idle：新步驟點亮，平滑捲動到該步驟
    if (prev.current === 'idle' && status !== 'idle') {
      ref.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    }
    prev.current = status
  }, [status])
  return (
    <section ref={ref} className={`relative rounded-card border p-3 ${RING[status] || RING.idle} ${active ? 'animate-step-in' : ''}`}>
      <header className="flex items-center gap-2">
        <span className={`flex h-6 w-6 items-center justify-center rounded-full text-xs font-bold text-white ${DOT[status] || DOT.idle}`}>
          {status === 'running' ? <Loader2 size={14} className="animate-spin" /> : status === 'idle' ? index : <Check size={14} />}
        </span>
        <h3 className="text-sm font-bold">{title}</h3>
      </header>
      {showHint && hint && <p className="mt-1 text-xs italic text-ink-600">{hint}</p>}
      {active && children && <div className="mt-2 text-sm">{children}</div>}
    </section>
  )
}
