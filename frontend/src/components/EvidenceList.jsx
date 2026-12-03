export default function EvidenceList({ evidence }) {
  if (!evidence || evidence.length === 0) return null
  return (
    <div>
      <h3 className="text-xs font-semibold text-gray-500 mb-1">判斷依據</h3>
      <ul className="list-disc pl-5 space-y-1 text-sm text-gray-800">
        {evidence.map((e, i) => (
          <li key={i}>{e}</li>
        ))}
      </ul>
    </div>
  )
}
