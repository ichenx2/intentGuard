import { CheckCircle2, AlertTriangle, XCircle, X } from 'lucide-react'
import { BankLogo } from '../bank/BankPhone.jsx'
import { NOTICE_TEXT, nt } from './util.js'

const STYLE = {
  allow: { Icon: CheckCircle2, cls: 'text-allow' },
  review: { Icon: AlertTriangle, cls: 'text-review' },
  block: { Icon: XCircle, cls: 'text-block' },
}

// 安心銀行的卡片授權推播通知：allow 已授權、review 需要你確認、block 已拒絕並暫停
export default function CardNotice({ notice, onClose }) {
  const s = STYLE[notice.decision]
  if (!s) return null
  return (
    <div
      data-testid="card-notice"
      className="absolute inset-x-3 top-2 z-20 animate-step-in rounded-2xl bg-white p-3 shadow-xl ring-1 ring-slate-200"
    >
      <div className="flex items-center gap-2 text-[11px] text-slate-500">
        <BankLogo size={22} />
        <span>安心銀行・信用卡 4417</span>
        <span className="ml-auto">現在</span>
        <button type="button" aria-label="關閉通知" onClick={onClose} className="rounded p-0.5 hover:bg-slate-100">
          <X size={12} />
        </button>
      </div>
      <div className={`mt-2 flex items-center gap-1.5 text-[15px] font-bold ${s.cls}`}>
        <s.Icon size={18} />
        卡片授權{NOTICE_TEXT[notice.decision]}
      </div>
      <p className="mt-1 text-[13px] leading-snug text-slate-800">
        {notice.merchant}　{nt(notice.amount)}
      </p>
      {notice.message && <p className="mt-1 text-[12px] text-slate-600">{notice.message}</p>}
    </div>
  )
}
