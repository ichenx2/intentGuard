import { useState } from 'react'
import { Bot } from 'lucide-react'
import SplitLayout from '../components/SplitLayout.jsx'
import ScenarioBar from '../components/ScenarioBar.jsx'
import BankPhone from '../components/bank/BankPhone.jsx'
import BillAssistant from '../components/agent/BillAssistant.jsx'
import ShoppingAssistant from '../components/agent/ShoppingAssistant.jsx'
import CardNotice from '../components/agent/CardNotice.jsx'
import AgentBackstage from '../components/agent/AgentBackstage.jsx'

const TABS = [
  { key: 'bill', label: '帳單助理' },
  { key: 'shopping', label: '購物助理' },
]

// 購物助理情境劇場：只標示走向，不提示預期結果
const SHOPPING_SCENARIOS = [
  { key: 'official', label: '官方有票' },
  { key: 'redirected', label: '被引導到其他網站' },
]

export default function AgentPage({ mode = 'theater' }) {
  const [tab, setTab] = useState('bill')
  const [notice, setNotice] = useState(null)
  const [result, setResult] = useState(null) // 幕後面板顯示的最新一筆付款
  const [pick, setPick] = useState(null)
  const [shopBusy, setShopBusy] = useState(false)

  const phone = (
    <BankPhone channel={null}>
      <div className="flex min-h-0 flex-1 flex-col">
        <header className="flex shrink-0 items-center gap-2 bg-indigo-700 px-4 py-2.5 text-white">
          <Bot size={18} />
          <span className="text-sm font-bold">小幫手 AI 助理</span>
          <span className="ml-auto text-[10px] opacity-70">第三方 App</span>
        </header>
        <div role="tablist" aria-label="助理切換" className="flex shrink-0 border-b border-slate-200 bg-white">
          {TABS.map((t) => (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={tab === t.key}
              onClick={() => setTab(t.key)}
              className={
                'flex-1 py-2 text-sm font-medium ' +
                (tab === t.key ? 'border-b-2 border-indigo-600 text-indigo-700' : 'text-slate-500')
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
      <SplitLayout left={phone} right={<AgentBackstage result={result} />} />
      {mode === 'theater' && tab === 'shopping' && (
        <ScenarioBar
          scenarios={SHOPPING_SCENARIOS}
          value={pick?.route}
          disabled={shopBusy}
          onSelect={(s) => setPick((p) => ({ route: s.key, n: (p?.n || 0) + 1 }))}
        />
      )}
    </>
  )
}
