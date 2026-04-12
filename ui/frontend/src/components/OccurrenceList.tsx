import type { Occurrence } from '../types'

interface Props { occurrences: Occurrence[] }

const FILE_COLOR: Record<string, string> = {
  'run3': '#818cf8',
  'run4': '#34d399',
  'unified': '#fb923c',
  'run2': '#f472b6',
}

function fileColor(file: string): string {
  for (const [k, v] of Object.entries(FILE_COLOR)) {
    if (file.includes(k)) return v
  }
  return 'var(--text-dim)'
}

export function OccurrenceList({ occurrences }: Props) {
  // deduplicate by carrier+county+plan
  const seen = new Set<string>()
  const deduped = occurrences.filter(o => {
    const key = `${o.carrier}|${o.county}|${o.plan}`
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })

  if (!deduped.length) return (
    <div style={{ color: 'var(--text-faint)', fontStyle: 'italic', fontSize: 12 }}>нет данных</div>
  )

  // group by file
  const byFile = new Map<string, Occurrence[]>()
  for (const o of deduped) {
    if (!byFile.has(o.file)) byFile.set(o.file, [])
    byFile.get(o.file)!.push(o)
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      {[...byFile.entries()].map(([file, occs]) => (
        <div key={file}>
          <div style={{ color: fileColor(file), fontSize: 11, fontWeight: 600, marginBottom: 4, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            {file.replace('.md', '')}
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
            {occs.slice(0, 12).map((o, i) => (
              <div key={i} style={{
                background: 'var(--bg3)',
                border: '1px solid var(--border)',
                borderRadius: 4,
                padding: '2px 8px',
                fontSize: 11,
                color: 'var(--text-dim)',
              }}>
                {o.county && <span style={{ color: 'var(--text)', fontWeight: 500 }}>{o.county}</span>}
                {o.carrier && <span style={{ color: 'var(--text-faint)' }}> · {o.carrier}</span>}
              </div>
            ))}
            {occs.length > 12 && (
              <div style={{ fontSize: 11, color: 'var(--text-faint)', padding: '2px 4px' }}>
                +{occs.length - 12} ещё
              </div>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}
