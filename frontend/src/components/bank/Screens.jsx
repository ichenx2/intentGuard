import { useState } from 'react'
import {
  ArrowLeftRight, Receipt, CreditCard, Globe, MoreHorizontal, ChevronLeft, CheckCircle2, User, UserPlus,
} from 'lucide-react'
import { BankLogo } from './BankPhone.jsx'
import { PAYEES, RECENT, INITIAL_BALANCE, NON_DESIGNATED_LIMIT, isDesignated } from './scenarios.js'

const fmt = (n) => Number(n || 0).toLocaleString()

function Header({ title, onBack }) {
  return (
    <div className="flex h-12 shrink-0 items-center gap-2 bg-bank-navy px-3 text-white">
      {onBack ? (
        <button type="button" onClick={onBack} aria-label="返回" className="rounded p-1 hover:bg-white/10">
          <ChevronLeft size={20} />
        </button>
      ) : (
        <BankLogo />
      )}
      <span className="text-base font-bold">{title}</span>
    </div>
  )
}

export function HomeScreen({ onTransfer, balance = INITIAL_BALANCE, recentNew = [] }) {
  const quick = [
    { label: '轉帳', Icon: ArrowLeftRight, active: true },
    { label: '繳費', Icon: Receipt },
    { label: '信用卡', Icon: CreditCard },
    { label: '外匯', Icon: Globe },
    { label: '更多', Icon: MoreHorizontal },
  ]
  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="bg-bank-navy px-4 pb-5 pt-2 text-white">
        <div className="flex items-center gap-2">
          <BankLogo />
          <span className="text-base font-bold">安心銀行</span>
        </div>
        <p className="mt-3 text-sm text-white/80">林小美 您好</p>
      </div>
      <div className="-mt-3 mx-4 rounded-xl bg-white p-4 shadow">
        <p className="text-xs text-slate-500">活期存款帳戶 ****1222</p>
        <p className="mt-1 text-xs text-slate-500">可用餘額</p>
        <p className="text-2xl font-bold text-bank-navy">NT$ {fmt(balance)}</p>
        <p className="mt-1 text-[11px] text-slate-500">已連結電子發票載具（示範）</p>
      </div>
      <div className="mx-4 mt-3 grid grid-cols-5 gap-1 rounded-xl bg-white p-3 shadow-sm">
        {quick.map(({ label, Icon, active }) => (
          <button
            key={label}
            type="button"
            disabled={!active}
            onClick={active ? onTransfer : undefined}
            className={'flex flex-col items-center gap-1 text-xs ' + (active ? 'text-bank-navy' : 'text-slate-400 cursor-default')}
          >
            <span className={'flex h-10 w-10 items-center justify-center rounded-full ' + (active ? 'bg-bank-teal/15 text-bank-teal' : 'bg-slate-100')}>
              <Icon size={18} />
            </span>
            {label}
          </button>
        ))}
      </div>
      <div className="mx-4 mt-3 min-h-0 flex-1 overflow-hidden rounded-xl bg-white p-3 shadow-sm">
        <h3 className="mb-1 text-sm font-bold text-slate-700">最近交易</h3>
        <ul className="divide-y divide-slate-100">
          {[...recentNew, ...RECENT].slice(0, 5).map((r, i) => (
            <li key={r.name + r.date + i} className="flex items-center justify-between py-2 text-sm">
              <span>
                <span className="block font-medium">{r.name}</span>
                <span className="text-xs text-slate-400">{r.date} · {r.memo}</span>
              </span>
              <span className="font-semibold text-slate-700">-{fmt(r.amount)}</span>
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
  const field = 'w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm'

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <Header title="轉帳" onBack={onBack} />
      <div className="min-h-0 flex-1 space-y-3 overflow-auto p-4">
        <div className="rounded-xl bg-white p-3 shadow-sm">
          <p className="text-xs text-slate-500">轉出帳戶</p>
          <p className="text-sm font-semibold">活期存款 ****1222</p>
          <p className="text-xs text-slate-500">可用餘額 NT$ {fmt(balance)}</p>
        </div>
        <div>
          <p className="mb-1 text-xs text-slate-500">常用收款人</p>
          <div className="flex gap-3 overflow-x-auto pb-1">
            {PAYEES.map((p) => (
              <button key={p.account} type="button" onClick={() => pick(p)} className="flex w-16 shrink-0 flex-col items-center gap-1 text-xs">
                <span className={'flex h-12 w-12 items-center justify-center rounded-full ' + (form.account === p.account ? 'bg-bank-navy text-white' : 'bg-slate-200 text-slate-600')}>
                  <User size={20} />
                </span>
                <span className="w-full truncate text-center">{p.name}</span>
              </button>
            ))}
            <button type="button" onClick={pickNew} className="flex w-16 shrink-0 flex-col items-center gap-1 text-xs">
              <span className={'flex h-12 w-12 items-center justify-center rounded-full border border-dashed ' + (newAccount ? 'border-bank-navy bg-bank-navy text-white' : 'border-slate-400 text-slate-500')}>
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
          <p className="text-xs text-slate-500">收款帳號 {form.account}</p>
        )}
        <div className="rounded-xl bg-white p-3 shadow-sm">
          <label htmlFor="bank-amount" className="text-xs text-slate-500">轉帳金額（TWD）</label>
          <div className="flex items-baseline gap-2">
            <span className="text-lg text-slate-500">NT$</span>
            <input
              id="bank-amount"
              type="number"
              min="1"
              inputMode="numeric"
              placeholder="0"
              className="w-full bg-transparent text-3xl font-bold text-bank-navy outline-none"
              value={form.amount}
              onChange={(e) => setForm({ ...form, amount: e.target.value })}
            />
          </div>
        </div>
        <input aria-label="附言" placeholder="附言（選填）" className={field} value={form.memo} onChange={(e) => setForm({ ...form, memo: e.target.value })} />
      </div>
      <div className="p-4">
        <button type="button" disabled={!valid} onClick={onNext} className="w-full rounded-xl bg-bank-teal py-3 font-bold text-white disabled:opacity-40">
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
        <div className="rounded-xl bg-white p-4 text-center shadow-sm">
          <p className="text-xs text-slate-500">轉帳金額</p>
          <p className="text-3xl font-bold text-bank-navy">NT$ {fmt(form.amount)}</p>
          {!isDesignated(form.account) && (
            <>
              <span data-testid="non-designated-tag" className="mt-2 inline-block rounded bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
                非約定轉帳
              </span>
              <p className="mt-1 text-xs text-slate-500">今日非約定轉帳剩餘額度 NT$ {fmt(limitLeft)}（示範）</p>
            </>
          )}
        </div>
        <dl className="divide-y divide-slate-100 rounded-xl bg-white px-4 shadow-sm">
          {rows.map(([k, v]) => (
            <div key={k} className="flex justify-between gap-3 py-3 text-sm">
              <dt className="text-slate-500">{k}</dt>
              <dd className="text-right font-medium">{v}</dd>
            </div>
          ))}
        </dl>
        {error && <p role="alert" className="text-sm text-block">{error}</p>}
      </div>
      <div className="p-4">
        <button type="button" disabled={loading} onClick={onConfirm} className="w-full rounded-xl bg-bank-teal py-3 font-bold text-white disabled:opacity-60">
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
        <p className="text-2xl font-bold text-bank-navy">NT$ {fmt(form.amount)}</p>
        <p className="text-sm text-slate-600">已轉給 {form.name || form.account}</p>
        <dl className="mt-2 w-full space-y-1 rounded-xl bg-white p-3 text-left text-sm shadow-sm">
          <div className="flex justify-between"><dt className="text-slate-500">交易序號</dt><dd>{serial}</dd></div>
          <div className="flex justify-between"><dt className="text-slate-500">交易時間</dt><dd>{now}</dd></div>
        </dl>
      </div>
      <div className="p-4">
        <button type="button" onClick={onDone} className="w-full rounded-xl bg-bank-navy py-3 font-bold text-white">完成</button>
      </div>
    </div>
  )
}
