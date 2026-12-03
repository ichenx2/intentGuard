import { MessageSquare, MessageCircle, Mail } from 'lucide-react'

const ICONS = { 簡訊: MessageSquare, LINE: MessageCircle, 私訊: Mail }
const COLORS = { 簡訊: 'bg-green-500', LINE: 'bg-[#06c755]', 私訊: 'bg-indigo-500' }

// 手機頂部的推播通知（可點擊；展開行為由 onOpen 決定）
export default function Notification({ notice, onOpen, expanded = false, copied = false, onCopy, onClose }) {
  const Icon = ICONS[notice.app] || MessageSquare
  if (expanded) {
    return (
      <div data-testid="notification-expanded" className="absolute inset-x-3 top-2 z-20 rounded-2xl bg-white p-3 shadow-xl ring-1 ring-slate-200">
        <div className="flex items-center gap-2 text-[11px] text-slate-500">
          <span className={`flex h-6 w-6 items-center justify-center rounded-md text-white ${COLORS[notice.app] || 'bg-slate-500'}`}>
            <Icon size={13} />
          </span>
          <span>{notice.app}・{notice.sender}</span>
        </div>
        <p className="mt-2 text-[14px] leading-relaxed text-slate-900">{notice.text}</p>
        <div className="mt-3 flex gap-2">
          <button type="button" data-testid="copy-account" onClick={onCopy} className="flex-1 rounded-lg bg-bank-navy py-2 text-[13px] font-medium text-white">
            {copied ? '已複製' : '複製帳號'}
          </button>
          <button type="button" onClick={onClose} className="rounded-lg border border-slate-300 px-4 py-2 text-[13px] text-slate-700">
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
      className="absolute inset-x-3 top-2 z-20 flex items-start gap-2.5 rounded-2xl bg-white/95 p-3 text-left shadow-lg ring-1 ring-slate-200"
    >
      <span className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-white ${COLORS[notice.app] || 'bg-slate-500'}`}>
        <Icon size={16} />
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex items-center justify-between text-[11px] text-slate-500">
          <span>{notice.app}・{notice.sender}</span>
          <span>現在</span>
        </span>
        <span className="mt-0.5 block text-[13px] leading-snug text-slate-900">{notice.text}</span>
      </span>
    </button>
  )
}
