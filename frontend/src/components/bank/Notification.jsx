import { MessageSquare, MessageCircle, Mail } from 'lucide-react'

const ICONS = { 簡訊: MessageSquare, LINE: MessageCircle, 私訊: Mail }
const COLORS = { 簡訊: 'bg-accent', LINE: 'bg-accent', 私訊: 'bg-agent' }

// 手機頂部的推播通知（可點擊；展開行為由 onOpen 決定）
export default function Notification({ notice, onOpen, expanded = false, copied = false, onCopy, onClose }) {
  const Icon = ICONS[notice.app] || MessageSquare
  if (expanded) {
    return (
      <div data-testid="notification-expanded" className="relative z-20 mx-3 mt-2 shrink-0 rounded-[20px] bg-white p-3 shadow-xl ring-1 ring-black/5">
        <div className="flex items-center gap-2 text-sm text-ink-600">
          <span className={`flex h-6 w-6 items-center justify-center rounded-md text-white ${COLORS[notice.app] || 'bg-ink-400'}`}>
            <Icon size={13} />
          </span>
          <span>{notice.app}・{notice.sender}</span>
        </div>
        <p className="mt-2 text-base leading-relaxed text-bank-navy">{notice.text}</p>
        <div className="mt-3 flex gap-2">
          <button type="button" data-testid="copy-account" onClick={onCopy} className="flex-1 rounded-btn bg-bank-teal py-3 text-base font-medium text-white">
            {copied ? '已複製' : '複製帳號'}
          </button>
          <button type="button" onClick={onClose} className="rounded-btn border border-line px-4 py-3 text-base text-ink-600">
            關閉
          </button>
        </div>
      </div>
    )
  }
  return (
    <button
      type="button"
      data-testid="notification"
      onClick={onOpen}
      className="relative z-20 mx-3 mt-2 flex shrink-0 items-start gap-2.5 rounded-[20px] bg-white/95 p-3 text-left shadow-lg backdrop-blur ring-1 ring-black/5"
    >
      <span className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-white ${COLORS[notice.app] || 'bg-ink-400'}`}>
        <Icon size={16} />
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex items-center justify-between text-sm text-ink-600">
          <span>{notice.app}・{notice.sender}</span>
          <span>現在</span>
        </span>
        <span className="mt-0.5 block text-base leading-snug text-bank-navy">{notice.text}</span>
      </span>
    </button>
  )
}
