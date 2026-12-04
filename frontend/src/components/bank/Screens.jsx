import { useState } from 'react'
import {
  ArrowLeftRight, Receipt, CreditCard, MoreHorizontal, ChevronLeft, CheckCircle2, User, UserPlus,
} from 'lucide-react'
import { BankLogo } from './BankPhone.jsx'
import { PAYEES, RECENT, INITIAL_BALANCE, NON_DESIGNATED_LIMIT, isDesignated } from './scenarios.js'

const fmt = (n) => Number(n || 0).toLocaleString()

function Header({ title, onBack }) {
  return (
    <div className="flex h-12 shrink-0 items-center gap-2 border-b border-line bg-white px-3 text-bank-navy">
      {onBack ? (
        <button type="button" onClick={onBack} aria-label="返回" className="rounded p-1 hover:bg-stage-bg">
          <ChevronLeft size={20} />
        </button>
      ) : (
        <BankLogo />
      )}
      <span className="text-lg font-bold">{title}</span>
    </div>
  )
}

// topSlot：頂部通知（在版面流中佔位，不覆蓋帳戶卡）
export function HomeScreen({ onTransfer, balance = INITIAL_BALANCE, recentNew = [], topSlot = null }) {
  const quick = [
    { label: '轉帳', Icon: ArrowLeftRight, active: true },
    { label: '繳費', Icon: Receipt },
    { label: '信用卡', Icon: CreditCard },
    { label: '更多', Icon: MoreHorizontal },
  ]
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {topSlot && <div className="flex shrink-0 flex-col bg-white pb-1">{topSlot}</div>}
      <div className="bg-white px-4 pb-8 pt-2 text-ink-900">
        <div className="flex items-center gap-2">
          <BankLogo />
          <span className="text-base font-semibold text-bank-navy">安心銀行</span>
        </div>
        <p className="mt-3 text-base text-ink-900">林小美 您好</p>
      </div>
      <div className="-mt-6 mx-4 rounded-2xl border border-line bg-white p-4 shadow-card">
        <p className="text-sm text-ink-600">活期存款帳戶 ****1222</p>
        <p className="mt-1 text-sm text-ink-600">可用餘額</p>
        <p className="text-[32px] font-bold leading-tight tabular-nums text-bank-navy">NT$ {fmt(balance)}</p>
      </div>
      <div className="mx-4 mt-3 grid grid-cols-4 gap-2 rounded-2xl border border-line bg-white p-3 shadow-card">
        {quick.map(({ label, Icon, active }) => (
          <button
            key={label}
            type="button"
            disabled={!active}
            onClick={active ? onTransfer : undefined}
            className={'flex flex-col items-center gap-1 text-base ' + (active ? 'text-bank-navy' : 'text-ink-600 cursor-default')}
          >
            <span className={'flex h-12 w-12 items-center justify-center rounded-full ' + (active ? 'bg-[#0071E3] text-white' : 'bg-line text-ink-600')}>
              <Icon size={22} />
            </span>
            {label}
          </button>
        ))}
      </div>
      <div className="mx-4 mt-3 min-h-0 flex-1 overflow-hidden rounded-2xl border border-line bg-white p-3 shadow-card">
        <h3 className="mb-1 text-base font-bold text-bank-navy">最近交易</h3>
        <ul className="divide-y divide-line">
          {[...recentNew, ...RECENT].slice(0, 5).map((r, i) => (
            <li key={r.name + r.date + i} className="flex items-center justify-between py-2 text-base">
              <span>
                <span className="block font-medium">{r.name}</span>
                <span className="text-sm text-ink-600">{r.date}</span>
              </span>
              <span className="font-semibold tabular-nums text-bank-navy">-{fmt(r.amount)}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

export function TransferScreen({ balance = INITIAL_BALANCE, form, setForm, onBack, onNext }) {
  const [newAccount, setNewAccount] = useState(
    !!form.account && !PAYEES.some((p) => p.account === form.account),
  )
  const amt = Number(form.amount)
  const valid = form.account.trim() && Number.isInteger(amt) && amt > 0

  function pick(p) {
    setNewAccount(false)
    setForm({ ...form, account: p.account, name: p.name, scenario: p.scenario, caller: undefined })
  }
  function pickNew() {
    setNewAccount(true)
    setForm({ ...form, account: '', name: '', scenario: 'scenario_2', caller: undefined })
  }
  const field = 'w-full rounded-btn border border-line bg-white px-3 py-3 text-base'

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <Header title="轉帳" onBack={onBack} />
      <div className="min-h-0 flex-1 space-y-3 overflow-auto p-4">
        <div className="rounded-2xl border border-line bg-white p-3 shadow-card">
          <p className="text-sm text-ink-600">轉出帳戶</p>
          <p className="text-sm font-semibold">活期存款 ****1222</p>
          <p className="text-sm text-ink-600">可用餘額 NT$ {fmt(balance)}</p>
        </div>
        <div>
          <p className="mb-1 text-sm text-ink-600">常用收款人</p>
          <div className="flex flex-wrap gap-x-2 gap-y-2">
            {PAYEES.map((p) => (
              <button key={p.account} type="button" onClick={() => pick(p)} className="flex w-[4.5rem] shrink-0 flex-col items-center gap-1 text-xs">
                <span className={'flex h-12 w-12 items-center justify-center rounded-full ' + (form.account === p.account ? 'bg-bank-navy text-white' : 'bg-line text-ink-600')}>
                  <User size={20} />
                </span>
                <span className="w-full whitespace-nowrap text-center">{p.name}</span>
              </button>
            ))}
            <button type="button" onClick={pickNew} className="flex w-[4.5rem] shrink-0 flex-col items-center gap-1 text-xs">
              <span className={'flex h-12 w-12 items-center justify-center rounded-full border border-dashed ' + (newAccount ? 'border-bank-navy bg-bank-navy text-white' : 'border-line text-ink-600')}>
                <UserPlus size={20} />
              </span>
              <span className="w-full text-center">輸入新帳號</span>
            </button>
          </div>
        </div>
        {(newAccount || (form.account && !PAYEES.some((p) => p.account === form.account))) && (
          <div className="space-y-2">
            <input aria-label="收款人名稱" placeholder="收款人名稱（選填）" className={field} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <input aria-label="收款人帳號" placeholder="收款人帳號" className={field} value={form.account} onChange={(e) => setForm({ ...form, account: e.target.value })} />
          </div>
        )}
        {form.account && PAYEES.some((p) => p.account === form.account) && (
          <p className="text-sm text-ink-600">收款帳號 {form.account}</p>
        )}
        <div className="rounded-2xl border border-line bg-white p-3 shadow-card">
          <label htmlFor="bank-amount" className="text-sm text-ink-600">轉帳金額（TWD）</label>
          <div className="flex items-baseline gap-2">
            <span className="text-lg text-ink-600">NT$</span>
            <input
              id="bank-amount"
              type="number"
              min="1"
              inputMode="numeric"
              placeholder="0"
              className="w-full bg-transparent text-[40px] font-bold tabular-nums text-bank-navy outline-none"
              value={form.amount}
              onChange={(e) => setForm({ ...form, amount: e.target.value })}
            />
          </div>
        </div>
        <input aria-label="附言" placeholder="附言（選填）" className={field} value={form.memo} onChange={(e) => setForm({ ...form, memo: e.target.value })} />
      </div>
      <div className="p-4">
        <button type="button" disabled={!valid} onClick={onNext} className="h-[52px] w-full rounded-btn bg-[#0071E3] text-lg font-bold text-white disabled:opacity-40">
          下一步
        </button>
      </div>
    </div>
  )
}

export function ConfirmScreen({ limitLeft = NON_DESIGNATED_LIMIT, form, loading, error, onBack, onConfirm }) {
  const rows = [
    ['轉出帳戶', '活期存款 ****1222'],
    ['轉入帳戶', form.account],
    ['收款人', form.name || '未命名收款人'],
    ...(form.memo ? [['附言', form.memo]] : []),
  ]
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <Header title="確認轉帳" onBack={loading ? undefined : onBack} />
      <div className="min-h-0 flex-1 space-y-3 overflow-auto p-4">
        <div className="rounded-2xl border border-line bg-white p-4 text-center shadow-card">
          <p className="text-sm text-ink-600">轉帳金額</p>
          <p className="text-[32px] font-bold tabular-nums text-bank-navy">NT$ {fmt(form.amount)}</p>
          {!isDesignated(form.account) && (
            <>
              <span data-testid="non-designated-tag" className="mt-2 inline-block rounded bg-review-soft px-3 py-1 text-sm font-medium text-review-deep">
                非約定轉帳
              </span>
              <p className="mt-1 text-sm text-ink-600">今日非約定轉帳剩餘額度 NT$ {fmt(limitLeft)}（示範）</p>
            </>
          )}
        </div>
        <dl className="divide-y divide-line rounded-2xl border border-line bg-white px-4 shadow-card">
          {rows.map(([k, v]) => (
            <div key={k} className="flex justify-between gap-3 py-3 text-base">
              <dt className="text-ink-600">{k}</dt>
              <dd className="text-right font-medium">{v}</dd>
            </div>
          ))}
        </dl>
        {error && <p role="alert" className="text-sm text-block">{error}</p>}
      </div>
      <div className="p-4">
        <button type="button" disabled={loading} onClick={onConfirm} className="h-[52px] w-full rounded-btn bg-[#0071E3] text-lg font-bold text-white disabled:opacity-60">
          {loading ? '處理中…' : '確認轉帳'}
        </button>
      </div>
    </div>
  )
}

export function SuccessScreen({ form, serial, onDone }) {
  const now = '2026-12-05 14:32'
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <Header title="轉帳結果" />
      <div className="flex flex-1 flex-col items-center gap-3 p-6 pt-10 text-center animate-step-in">
        <CheckCircle2 size={72} className="text-allow" />
        <h2 className="text-xl font-bold">轉帳成功</h2>
        <p className="text-[32px] font-bold tabular-nums text-bank-navy">NT$ {fmt(form.amount)}</p>
        <p className="text-base text-ink-600">已轉給 {form.name || form.account}</p>
        <dl className="mt-2 w-full space-y-1 rounded-2xl border border-line bg-white p-3 text-left text-sm shadow-card">
          <div className="flex justify-between"><dt className="text-ink-600">交易序號</dt><dd>{serial}</dd></div>
          <div className="flex justify-between"><dt className="text-ink-600">交易時間</dt><dd>{now}</dd></div>
        </dl>
      </div>
      <div className="p-4">
        <button type="button" onClick={onDone} className="h-[52px] w-full rounded-btn bg-[#0071E3] text-lg font-bold text-white">完成</button>
      </div>
    </div>
  )
}
