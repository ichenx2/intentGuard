// 左 44% 主舞台、右 56% 幕後解說面板
export default function SplitLayout({ left, right }) {
  return (
    <div className="flex min-h-0 flex-1">
      <div className="flex w-[44%] items-center justify-center overflow-auto p-3">{left}</div>
      <aside className="w-[56%] overflow-auto border-l border-slate-200 bg-slate-50 p-4">{right}</aside>
    </div>
  )
}
