// 舞台版面（規格 1、6.4）：左欄手機（依內容寬度）、整體置中最大寬 1320px、右欄旁白＋卡片＋進度列；左右欄間距 48px、畫面外距 32px
export default function SplitLayout({ left, right }) {
  return (
    <div className="mx-auto flex min-h-0 w-full max-w-[1320px] flex-1 gap-[72px] overflow-hidden p-margin">
      <div className="flex min-h-0 shrink-0 items-center justify-center overflow-hidden">{left}</div>
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">{right}</div>
    </div>
  )
}
