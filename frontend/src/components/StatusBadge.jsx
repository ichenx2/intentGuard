import { CheckCircle2, AlertTriangle, XCircle } from 'lucide-react'

export const DECISION_STYLES = {
  allow: { label: 'ALLOW', text: '放行', cls: 'bg-allow-soft text-allow border-transparent', Icon: CheckCircle2 },
  review: { label: 'REVIEW', text: '多問一次', cls: 'bg-review-soft text-review border-transparent', Icon: AlertTriangle },
  block: { label: 'BLOCK', text: '攔阻', cls: 'bg-block-soft text-block border-transparent', Icon: XCircle },
}

export default function StatusBadge({ decision, size = 'md', showText = false }) {
  const key = String(decision || '').toLowerCase()
  const s = DECISION_STYLES[key]
  if (!s) return null
  const sizing = size === 'lg' ? 'px-4 py-2 text-xl font-bold' : 'px-2 py-0.5 text-xs font-semibold'
  const icon = size === 'lg' ? 22 : 14
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border ${sizing} ${s.cls}`}>
      <s.Icon size={icon} />
      {s.label}
      {showText && <span className="font-normal">{s.text}</span>}
    </span>
  )
}
