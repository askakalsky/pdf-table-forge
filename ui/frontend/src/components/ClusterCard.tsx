import { useState, useEffect, useRef } from 'react'
import type { Cluster } from '../types'
import { OccurrenceList } from './OccurrenceList'

interface Props {
  cluster: Cluster
  allClusters: Cluster[]
  onConfirm: (canonical: string, names: string[]) => void
  onSkip: () => void
  onSplit: (name: string) => void
  onMergeTo: (targetId: number) => void
  onPrev: () => void
  onNext: () => void
  index: number
  total: number
}

export function ClusterCard({
  cluster, allClusters, onConfirm, onSkip, onSplit, onMergeTo,
  onPrev, onNext, index, total,
}: Props) {
  const [canonical, setCanonical] = useState(cluster.canonical)
  const [names, setNames] = useState<string[]>(cluster.names)
  const [mergeSearch, setMergeSearch] = useState('')
  const [showMerge, setShowMerge] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  // reset on cluster change
  useEffect(() => {
    setCanonical(cluster.canonical)
    setNames(cluster.names)
    setMergeSearch('')
    setShowMerge(false)
  }, [cluster.id, cluster.canonical, cluster.names])

  // keyboard shortcuts
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName
      if (tag === 'INPUT' || tag === 'TEXTAREA') return

      if (e.key === 'Enter') { onConfirm(canonical, names); return }
      if (e.key === ' ') { e.preventDefault(); onSkip(); return }
      if (e.key === 'ArrowRight' || e.key === 'l') { onNext(); return }
      if (e.key === 'ArrowLeft' || e.key === 'h') { onPrev(); return }
      if (e.key === 'e') { inputRef.current?.focus(); return }
      if (e.key === 'm') { setShowMerge(v => !v); return }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [canonical, names, onConfirm, onSkip, onNext, onPrev])

  const confidence = cluster.confidence
  const confColor = confidence >= 96 ? 'var(--success)' : confidence >= 82 ? 'var(--warn)' : 'var(--danger)'

  const mergeCandidates = allClusters.filter(c =>
    c.id !== cluster.id &&
    (mergeSearch ? c.canonical.toLowerCase().includes(mergeSearch.toLowerCase()) : true)
  ).slice(0, 8)

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>

      {/* ── header ── */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <span style={{ color: 'var(--text-faint)', fontSize: 13 }}>
            {index + 1} / {total}
          </span>
          <div style={{
            padding: '2px 10px',
            borderRadius: 99,
            fontSize: 12,
            fontWeight: 600,
            background: `${confColor}22`,
            color: confColor,
            border: `1px solid ${confColor}44`,
          }}>
            {confidence.toFixed(0)}% схожесть
          </div>
          {cluster.confirmed && (
            <div style={{ color: 'var(--success)', fontSize: 12 }}>✓ подтверждено</div>
          )}
          {cluster.auto_confirmed && (
            <div style={{ color: 'var(--text-faint)', fontSize: 12 }}>авто</div>
          )}
        </div>

        <div style={{ display: 'flex', gap: 8 }}>
          <Btn onClick={onPrev} dim>← <kbd>H</kbd></Btn>
          <Btn onClick={onNext} dim>→ <kbd>L</kbd></Btn>
        </div>
      </div>

      {/* ── main grid ── */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>

        {/* left: variants */}
        <div style={{ background: 'var(--bg2)', border: '1px solid var(--border)', borderRadius: 10, padding: 16 }}>
          <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: 12 }}>
            <div style={{ color: 'var(--text-faint)', fontSize: 11, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.08em' }}>
              Варианты названий ({cluster.names.length})
            </div>
            {names.length < cluster.names.length && (
              <div style={{ fontSize: 11, color: 'var(--warn)' }}>
                {cluster.names.length - names.length} снятых → новые кластеры
              </div>
            )}
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            {cluster.names.map(name => (
              <div key={name} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <input
                  type="checkbox"
                  checked={names.includes(name)}
                  onChange={e => setNames(e.target.checked ? [...names, name] : names.filter(n => n !== name))}
                  style={{ accentColor: 'var(--accent)', width: 15, height: 15, cursor: 'pointer' }}
                />
                <span style={{
                  flex: 1,
                  fontSize: 13,
                  color: names.includes(name) ? 'var(--text)' : 'var(--text-faint)',
                  textDecoration: names.includes(name) ? 'none' : 'line-through',
                }}>
                  {name}
                </span>
                <button
                  onClick={() => onSplit(name)}
                  title="Выделить в отдельный кластер"
                  className="btn-icon"
                >
                  ✂
                </button>
              </div>
            ))}
          </div>
        </div>

        {/* right: canonical + context */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>

          <div style={{ background: 'var(--bg2)', border: '1px solid var(--border)', borderRadius: 10, padding: 16 }}>
            <div style={{ color: 'var(--text-faint)', fontSize: 11, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 10 }}>
              Канонич. название <kbd>E</kbd>
            </div>
            <input
              ref={inputRef}
              value={canonical}
              onChange={e => setCanonical(e.target.value)}
              style={{ width: '100%', fontSize: 14, fontWeight: 500 }}
            />
            <div style={{ marginTop: 8, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {cluster.names.map(n => (
                <button
                  key={n}
                  onClick={() => setCanonical(n)}
                  style={{
                    background: canonical === n ? 'var(--accent)' : 'var(--bg3)',
                    color: canonical === n ? '#fff' : 'var(--text-dim)',
                    padding: '2px 8px',
                    fontSize: 11,
                    border: '1px solid var(--border)',
                  }}
                >
                  {n.length > 30 ? n.slice(0, 28) + '…' : n}
                </button>
              ))}
            </div>
          </div>

          {/* occurrences */}
          <div style={{ background: 'var(--bg2)', border: '1px solid var(--border)', borderRadius: 10, padding: 16, flex: 1 }}>
            <div style={{ color: 'var(--text-faint)', fontSize: 11, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 10 }}>
              Встречается в ({cluster.occurrences.length} строк)
            </div>
            <OccurrenceList occurrences={cluster.occurrences} />
          </div>
        </div>
      </div>

      {/* ── merge panel ── */}
      {showMerge && (
        <div style={{ background: 'var(--bg2)', border: '1px solid var(--border)', borderRadius: 10, padding: 16 }}>
          <div style={{ color: 'var(--text-faint)', fontSize: 11, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.08em', marginBottom: 10 }}>
            Объединить с кластером
          </div>
          <input
            placeholder="Поиск..."
            value={mergeSearch}
            onChange={e => setMergeSearch(e.target.value)}
            style={{ width: '100%', marginBottom: 10 }}
            autoFocus
          />
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            {mergeCandidates.map(c => (
              <div key={c.id} style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <span style={{ flex: 1, fontSize: 13, color: 'var(--text-dim)' }}>{c.canonical}</span>
                <span style={{ fontSize: 11, color: 'var(--text-faint)' }}>{c.names.length} вар.</span>
                <Btn onClick={() => { onMergeTo(c.id); setShowMerge(false) }} accent>
                  → объединить
                </Btn>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ── action bar ── */}
      <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end', alignItems: 'center' }}>
        <div style={{ flex: 1, display: 'flex', gap: 12, color: 'var(--text-faint)', fontSize: 12 }}>
          <span><kbd>Enter</kbd> подтвердить</span>
          <span><kbd>Space</kbd> пропустить</span>
          <span><kbd>E</kbd> редактировать</span>
          <span><kbd>M</kbd> объединить</span>
        </div>

        <Btn onClick={() => setShowMerge(v => !v)} dim>
          🔗 Объединить <kbd>M</kbd>
        </Btn>
        <Btn onClick={onSkip}>
          Пропустить <kbd>Space</kbd>
        </Btn>
        <Btn onClick={() => onConfirm(canonical, names)} accent>
          ✓ Подтвердить <kbd>Enter</kbd>
        </Btn>
      </div>
    </div>
  )
}

function Btn({ children, onClick, accent, dim }: {
  children: React.ReactNode
  onClick: () => void
  accent?: boolean
  dim?: boolean
}) {
  return (
    <button
      onClick={onClick}
      className={accent ? 'btn-accent' : 'btn'}
      style={{
        padding: '7px 14px',
        fontSize: 13,
        fontWeight: 500,
        background: accent ? 'var(--accent)' : dim ? 'var(--bg3)' : 'var(--bg2)',
        color: accent ? '#fff' : 'var(--text)',
        border: accent ? '1px solid transparent' : undefined,
        display: 'flex',
        alignItems: 'center',
        gap: 6,
      }}
    >
      {children}
    </button>
  )
}
