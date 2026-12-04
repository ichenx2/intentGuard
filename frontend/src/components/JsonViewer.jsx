import { useState } from 'react'
import { ChevronDown, ChevronRight } from 'lucide-react'

function Value({ v }) {
  if (v === null) return <span className="text-ink-400">null</span>
  if (typeof v === 'string') return <span className="text-accent">"{v}"</span>
  if (typeof v === 'number') return <span className="text-accent">{v}</span>
  if (typeof v === 'boolean') return <span className="text-review">{String(v)}</span>
  return <span>{String(v)}</span>
}

function Node({ name, value, highlight, depth }) {
  const [open, setOpen] = useState(true)
  const isObj = value !== null && typeof value === 'object'
  const hl = highlight && highlight.has(name) ? 'bg-inject-bg rounded' : ''
  const pad = { paddingLeft: depth * 14 }
  if (!isObj) {
    return (
      <div style={pad} className={hl}>
        {name !== undefined && <span className="text-ink-600">"{name}"</span>}
        {name !== undefined && ': '}
        <Value v={value} />
      </div>
    )
  }
  const entries = Array.isArray(value) ? value.map((x, i) => [i, x]) : Object.entries(value)
  const [o, c] = Array.isArray(value) ? ['[', ']'] : ['{', '}']
  return (
    <div>
      <div style={pad} className={`flex items-center ${hl}`}>
        <button type="button" onClick={() => setOpen(!open)} className="mr-0.5 text-ink-600" aria-label="摺疊">
          {open ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
        </button>
        {name !== undefined && typeof name === 'string' && <span className="text-ink-600">"{name}": </span>}
        <span>{o}</span>
        {!open && <span className="text-ink-400"> … {entries.length} {c}</span>}
      </div>
      {open && entries.map(([k, v]) => <Node key={k} name={Array.isArray(value) ? undefined : k} value={v} highlight={highlight} depth={depth + 1} />)}
      {open && <div style={pad}>{c}</div>}
    </div>
  )
}

// highlight: 要高亮的欄位名稱陣列
export default function JsonViewer({ data, highlight = [] }) {
  return (
    <div className="overflow-auto rounded bg-ink-900/5 p-2 font-mono text-xs leading-5">
      <Node value={data} highlight={new Set(highlight)} depth={0} />
    </div>
  )
}
