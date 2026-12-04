import { useEffect, useState } from 'react'
import { Bot } from 'lucide-react'
import SplitLayout from '../components/SplitLayout.jsx'
import BankPhone from '../components/bank/BankPhone.jsx'
import BillAssistant from '../components/agent/BillAssistant.jsx'
import ShoppingAssistant from '../components/agent/ShoppingAssistant.jsx'
import CardNotice from '../components/agent/CardNotice.jsx'
import AgentBackstage from '../components/agent/AgentBackstage.jsx'
import TicketAct from '../components/agent/TicketAct.jsx'

const TABS = [
  { key: 'bill', label: '帳單助理' },
  { key: 'shopping', label: '購物助理' },
]

// 購物助理情境劇場：只標示走向，不提示預期結果
export const SHOPPING_SCENARIOS = [
  { key: 'official', label: '官方有票' },
  { key: 'redirected', label: '被引導到其他網站' },
]

export default function AgentPage({ mode = 'theater', pickRequest = null }) {
  const [tab, setTab] = useState('bill')
  const [notice, setNotice] = useState(null)
  const [result, setResult] = useState(null) // 幕後面板顯示的最新一筆付款
  const [pick, setPick] = useState(null)
  const [, setShopBusy] = useState(false)

  // 頂列「情境」選單選定購物情境時套用
  useEffect(() => {
    if (!pickRequest) return
    setTab('shopping')
    setPick({ route: pickRequest.key, n: pickRequest.n })
  }, [pickRequest])

  // 舞台模式：第二幕主線（AI 助理代購門票，規格 3.0–3.2）。其他路徑與帳單助理在自由操作（規格 3.3）
  if (mode !== 'free') return <TicketAct />

  const phone = (
    <BankPhone channel={null}>
      <div className="flex min-h-0 flex-1 flex-col">
        <header className="flex shrink-0 items-center gap-2 border-b border-line bg-white px-4 py-2.5 text-ink-900">
          <Bot size={18} />
          <span className="text-sm font-bold">小幫手 AI 助理</span>
          <span className="ml-auto text-[10px] opacity-70">第三方 App</span>
        </header>
        <div role="tablist" aria-label="助理切換" className="flex shrink-0 border-b border-line bg-white">
          {TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={tab === t.key}
              onClick={() => setTab(t.key)}
              className={
                'flex-1 py-2 text-sm font-medium ' +
                (tab === t.key ? 'border-b-2 border-agent text-agent' : 'text-ink-600')
              }
            >
              {t.label}
            </button>
          ))}
        </div>
        <div className={tab === 'bill' ? 'min-h-0 flex-1 overflow-auto' : 'hidden'}>
          <BillAssistant mode={mode} onResult={setResult} onNotice={setNotice} />
        </div>
        <div className={tab === 'shopping' ? 'flex min-h-0 flex-1 flex-col' : 'hidden'}>
          <ShoppingAssistant
            mode={mode}
            pick={pick}
            onResult={setResult}
            onNotice={setNotice}
            onBusy={setShopBusy}
          />
        </div>
      </div>
      {notice && <CardNotice notice={notice} onClose={() => setNotice(null)} />}
    </BankPhone>
  )

  return (
    <>
      <SplitLayout left={phone} right={<div className="min-h-0 flex-1 overflow-auto"><AgentBackstage result={result} /></div>} />
    </>
  )
}
