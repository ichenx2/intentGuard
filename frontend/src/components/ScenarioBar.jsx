// 底部情境列：分段按鈕，一鍵帶入情境
export default function ScenarioBar({ scenarios, value, onSelect, disabled }) {
  return (
    <div className="flex items-center gap-3 border-t border-slate-200 bg-white px-4 py-2">
      <span className="shrink-0 text-xs text-slate-500">情境</span>
      <div className="inline-flex overflow-hidden rounded-lg border border-slate-300">
        {scenarios.map((s) => (
          <button
            key={s.key}
            type="button"
            disabled={disabled}
            onClick={() => onSelect(s)}
            className={
              'border-r border-slate-300 px-3 py-1.5 text-sm last:border-r-0 disabled:opacity-50 ' +
              (value === s.key ? 'bg-bank-navy text-white' : 'bg-white text-slate-700 hover:bg-slate-100')
            }
          >
            {s.label}
          </button>
        ))}
      </div>
      <span className="ml-auto shrink-0 text-xs text-slate-400">示範資料</span>
    </div>
  )
}
