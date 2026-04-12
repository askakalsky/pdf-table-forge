import { useState, useCallback, useRef } from 'react'
import type { Cluster, Progress } from '../types'
import { useApi } from '../hooks/useApi'
import { ProgressBar } from './ProgressBar'
import { ClusterCard } from './ClusterCard'

type FilterMode = 'pending' | 'all' | 'confirmed'

interface Props {
  onStatusChange?: () => void   // notify parent to refresh pipeline status
}

export function Stage3Panel({ onStatusChange }: Props) {
  const api = useApi()
  const apiRef = useRef(api)
  apiRef.current = api

  const [clusters, setClusters] = useState<Cluster[]>([])
  const [progress, setProgress] = useState<Progress | null>(null)
  const [index, setIndex] = useState(0)
  const [filter, setFilter] = useState<FilterMode>('pending')
  const [exportMsg, setExportMsg] = useState<string | null>(null)
  const [toast, setToast] = useState<string | null>(null)
  const [loaded, setLoaded] = useState(false)

  const showToast = (msg: string) => {
    setToast(msg)
    setTimeout(() => setToast(null), 2200)
  }

  const loadAll = useCallback(async () => {
    const [cs, prog] = await Promise.all([
      apiRef.current.fetchClusters(),
      apiRef.current.fetchProgress(),
    ])
    if (cs) setClusters(cs)
    if (prog) setProgress(prog)
    setLoaded(true)
  }, [])

  // load on first mount
  const loadedRef = useRef(false)
  if (!loadedRef.current) {
    loadedRef.current = true
    loadAll()
  }

  const visible = clusters.filter(c =>
    filter === 'pending' ? !c.confirmed :
    filter === 'confirmed' ? c.confirmed : true
  )

  const current = visible[index] ?? null

  const advance = useCallback(() => {
    setIndex(i => Math.min(i + 1, visible.length - 1))
  }, [visible.length])

  const retreat = useCallback(() => {
    setIndex(i => Math.max(i - 1, 0))
  }, [])

  const refreshProgress = async () => {
    const p = await api.fetchProgress()
    if (p) {
      setProgress(p)
      onStatusChange?.()
    }
  }

  const handleConfirm = async (canonical: string, names: string[]) => {
    if (!current) return
    const result = await api.confirm(current.id, canonical, names)
    if (!result) return
    const { cluster: updated, new_clusters } = result
    setClusters(cs => {
      const base = cs.map(c => c.id === updated.id ? updated : c)
      return [...base, ...new_clusters]
    })
    await refreshProgress()
    const msg = new_clusters.length > 0
      ? `✓ Подтверждено · ${new_clusters.length} вар. → новые кластеры`
      : '✓ Подтверждено'
    showToast(msg)
    advance()
  }

  const handleSkip = async () => {
    if (!current) return
    const updated = await api.skip(current.id)
    if (!updated) return
    setClusters(cs => cs.map(c => c.id === updated.id ? updated : c))
    await refreshProgress()
    advance()
  }

  const handleSplit = async (name: string) => {
    if (!current) return
    const result = await api.split(current.id, name)
    if (!result) return
    setClusters(cs => {
      const filtered = cs.map(c => c.id === result.original.id ? result.original : c)
      return [...filtered, result.new]
    })
    showToast(`✂ Выделено: "${name}"`)
  }

  const handleMerge = async (targetId: number) => {
    if (!current) return
    const updated = await api.merge(current.id, targetId)
    if (!updated) return
    setClusters(cs => cs.filter(c => c.id !== current.id).map(c => c.id === updated.id ? updated : c))
    await refreshProgress()
    showToast('🔗 Объединено')
    setIndex(i => Math.max(i - 1, 0))
  }

  const handleExport = async () => {
    const result = await api.exportMap()
    if (result) {
      setExportMsg(`✓ Экспортировано ${result.entries} записей → ${result.path}`)
      setTimeout(() => setExportMsg(null), 5000)
      onStatusChange?.()
    }
  }

  const pendingCount = clusters.filter(c => !c.confirmed).length
  const confirmedCount = clusters.filter(c => c.confirmed).length

  if (!loaded) {
    return (
      <div style={{ padding: 48, textAlign: 'center', color: 'var(--text-faint)' }}>
        Загрузка кластеров…
      </div>
    )
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>

      {/* header row */}
      <div style={{
        display: 'flex', alignItems: 'center', gap: 20,
        marginBottom: 12, flexWrap: 'wrap',
      }}>
        <div style={{ flex: 1 }}>
          <ProgressBar progress={progress} />
        </div>
        {api.loading && (
          <div style={{ width: 16, height: 16, borderRadius: '50%', border: '2px solid var(--accent)', borderTopColor: 'transparent', animation: 'spin 0.6s linear infinite' }} />
        )}
        <button
          onClick={handleExport}
          style={{
            background: 'var(--success)', color: '#000',
            padding: '7px 16px', fontWeight: 600, fontSize: 13,
            borderRadius: 8,
            opacity: (progress?.pending ?? 1) > 0 ? 0.6 : 1,
          }}
        >
          ↓ Экспорт JSON
        </button>
      </div>

      {/* filter tabs */}
      <div style={{
        borderBottom: '1px solid var(--border)',
        display: 'flex', gap: 0, marginBottom: 16,
      }}>
        {([
          ['pending', `Ожидают (${pendingCount})`],
          ['confirmed', `Подтверждено (${confirmedCount})`],
          ['all', `Все (${clusters.length})`],
        ] as [FilterMode, string][]).map(([mode, label]) => (
          <button
            key={mode}
            onClick={() => { setFilter(mode); setIndex(0) }}
            style={{
              background: 'transparent',
              color: filter === mode ? 'var(--accent)' : 'var(--text-faint)',
              borderBottom: filter === mode ? '2px solid var(--accent)' : '2px solid transparent',
              borderRadius: 0,
              padding: '10px 16px',
              fontSize: 13,
              fontWeight: filter === mode ? 600 : 400,
              transition: 'color var(--transition), border-color var(--transition)',
            }}
          >
            {label}
          </button>
        ))}
      </div>

      {/* errors / export message */}
      {api.error && (
        <div style={{ background: '#ef444422', border: '1px solid #ef4444', borderRadius: 8, padding: 12, marginBottom: 16, color: '#ef4444' }}>
          Ошибка: {api.error}
        </div>
      )}
      {exportMsg && (
        <div style={{ background: '#22c55e22', border: '1px solid #22c55e', borderRadius: 8, padding: 12, marginBottom: 16, color: '#22c55e' }}>
          {exportMsg}
        </div>
      )}

      {/* content */}
      <div style={{ flex: 1 }}>
        {visible.length === 0 ? (
          <div style={{ textAlign: 'center', paddingTop: 60, color: 'var(--text-faint)' }}>
            {filter === 'pending' ? (
              <>
                <div style={{ fontSize: 48, marginBottom: 16 }}>🎉</div>
                <div style={{ fontSize: 18, fontWeight: 600, color: 'var(--text)', marginBottom: 8 }}>
                  Все кластеры проверены!
                </div>
                <div style={{ marginBottom: 24 }}>Нажмите «Экспорт JSON» чтобы сохранить результат.</div>
                <button
                  onClick={handleExport}
                  style={{ background: 'var(--success)', color: '#000', padding: '10px 24px', fontWeight: 700, fontSize: 15, borderRadius: 8 }}
                >
                  ↓ Экспортировать name_map.json
                </button>
              </>
            ) : (
              <div>Нет кластеров в этой категории.</div>
            )}
          </div>
        ) : current ? (
          <ClusterCard
            cluster={current}
            allClusters={clusters}
            onConfirm={handleConfirm}
            onSkip={handleSkip}
            onSplit={handleSplit}
            onMergeTo={handleMerge}
            onPrev={retreat}
            onNext={advance}
            index={index}
            total={visible.length}
          />
        ) : null}
      </div>

      {/* toast */}
      {toast && (
        <div style={{
          position: 'fixed', bottom: 24, left: '50%', transform: 'translateX(-50%)',
          background: 'var(--bg3)', border: '1px solid var(--border)',
          borderRadius: 8, padding: '10px 20px',
          color: 'var(--text)', fontSize: 14, fontWeight: 500,
          boxShadow: '0 4px 20px #0008',
          zIndex: 999,
          animation: 'fadeIn 150ms ease',
        }}>
          {toast}
        </div>
      )}
    </div>
  )
}
