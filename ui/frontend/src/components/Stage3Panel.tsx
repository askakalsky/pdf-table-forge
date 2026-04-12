import { useState, useCallback, useRef, useEffect } from 'react'
import type { Cluster, Progress } from '../types'
import { useApi } from '../hooks/useApi'
import { ProgressBar } from './ProgressBar'
import { ClusterCard } from './ClusterCard'

type FilterMode = 'pending' | 'all' | 'confirmed'

type HistoryEntry =
  | { type: 'confirm'; clusterId: number; prev: Cluster; newClusterIds: number[] }
  | { type: 'skip'; clusterId: number; prev: Cluster }
  | { type: 'split'; originalPrev: Cluster; newClusterId: number }
  | { type: 'merge'; removedCluster: Cluster; targetPrev: Cluster }

interface Props {
  onStatusChange?: () => void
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
  const [searchQuery, setSearchQuery] = useState('')
  const [history, setHistory] = useState<HistoryEntry[]>([])
  const searchRef = useRef<HTMLInputElement>(null)

  const showToast = (msg: string) => {
    setToast(msg)
    setTimeout(() => setToast(null), 2200)
  }

  const pushHistory = (entry: HistoryEntry) =>
    setHistory(h => [...h.slice(-19), entry])

  const loadAll = useCallback(async () => {
    const [cs, prog] = await Promise.all([
      apiRef.current.fetchClusters(),
      apiRef.current.fetchProgress(),
    ])
    if (cs) setClusters(cs)
    if (prog) setProgress(prog)
    setLoaded(true)
  }, [])

  const loadedRef = useRef(false)
  if (!loadedRef.current) {
    loadedRef.current = true
    loadAll()
  }

  // Ctrl+F to focus search
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === 'f') {
        e.preventDefault()
        searchRef.current?.focus()
        searchRef.current?.select()
      }
      if ((e.ctrlKey || e.metaKey) && e.key === 'z') {
        e.preventDefault()
        handleUndo()
      }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  })

  const visible = clusters.filter(c => {
    const modeOk =
      filter === 'pending' ? !c.confirmed :
      filter === 'confirmed' ? c.confirmed : true
    if (!modeOk) return false
    if (!searchQuery.trim()) return true
    const q = searchQuery.toLowerCase()
    return c.canonical.toLowerCase().includes(q) ||
      c.names.some(n => n.toLowerCase().includes(q))
  })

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
    const prev = { ...current, names: [...current.names] }
    const result = await api.confirm(current.id, canonical, names)
    if (!result) return
    const { cluster: updated, new_clusters } = result
    pushHistory({ type: 'confirm', clusterId: current.id, prev, newClusterIds: new_clusters.map(nc => nc.id) })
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
    const prev = { ...current, names: [...current.names] }
    const updated = await api.skip(current.id)
    if (!updated) return
    pushHistory({ type: 'skip', clusterId: current.id, prev })
    setClusters(cs => cs.map(c => c.id === updated.id ? updated : c))
    await refreshProgress()
    advance()
  }

  const handleSplit = async (name: string) => {
    if (!current) return
    const prev = { ...current, names: [...current.names] }
    const result = await api.split(current.id, name)
    if (!result) return
    pushHistory({ type: 'split', originalPrev: prev, newClusterId: result.new.id })
    setClusters(cs => {
      const filtered = cs.map(c => c.id === result.original.id ? result.original : c)
      return [...filtered, result.new]
    })
    showToast(`✂ Выделено: "${name}"`)
  }

  const handleMerge = async (targetId: number) => {
    if (!current) return
    const removedCluster = { ...current, names: [...current.names] }
    const target = clusters.find(c => c.id === targetId)
    if (!target) return
    const targetPrev = { ...target, names: [...target.names] }
    const updated = await api.merge(current.id, targetId)
    if (!updated) return
    pushHistory({ type: 'merge', removedCluster, targetPrev })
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

  const handleBulkConfirmAuto = async () => {
    const autoList = clusters.filter(c => c.auto_confirmed && !c.confirmed)
    if (autoList.length === 0) return
    const result = await api.bulkSkip(autoList.map(c => c.id))
    if (!result) return
    const updatedById = Object.fromEntries(result.updated.map(c => [c.id, c]))
    setClusters(cs => cs.map(c => updatedById[c.id] ?? c))
    await refreshProgress()
    showToast(`✓ Подтверждено ${result.updated.length} авто-кластеров`)
  }

  const handleUndo = async () => {
    if (history.length === 0) return
    const last = history[history.length - 1]
    setHistory(h => h.slice(0, -1))

    if (last.type === 'confirm' || last.type === 'skip') {
      const restored = await api.restoreCluster(
        last.clusterId, last.prev.canonical, last.prev.names, last.prev.confirmed
      )
      if (!restored) return
      // also delete any new clusters created by split-on-confirm
      if (last.type === 'confirm') {
        await Promise.all(last.newClusterIds.map(id => api.deleteCluster(id)))
        setClusters(cs =>
          cs
            .filter(c => !last.newClusterIds.includes(c.id))
            .map(c => c.id === restored.id ? restored : c)
        )
      } else {
        setClusters(cs => cs.map(c => c.id === restored.id ? restored : c))
      }
      await refreshProgress()
      showToast('↩ Отменено')
    } else if (last.type === 'split') {
      // restore original cluster and delete the split-off one
      const [restored] = await Promise.all([
        api.restoreCluster(
          last.originalPrev.id,
          last.originalPrev.canonical,
          last.originalPrev.names,
          last.originalPrev.confirmed
        ),
        api.deleteCluster(last.newClusterId),
      ])
      if (!restored) return
      setClusters(cs =>
        cs
          .filter(c => c.id !== last.newClusterId)
          .map(c => c.id === restored.id ? restored : c)
      )
      showToast('↩ Отменено')
    } else if (last.type === 'merge') {
      // restore both the removed cluster and the target to their pre-merge states
      // We need to re-create the removed cluster by restoring target and then
      // creating a new cluster via confirm (tricky) — simplest: restore target
      // and reload all clusters from server
      await api.restoreCluster(
        last.targetPrev.id,
        last.targetPrev.canonical,
        last.targetPrev.names,
        last.targetPrev.confirmed
      )
      // Since the removed cluster is gone on the server, we can't undo merges fully
      // without a dedicated restore-merge endpoint. Reload to get consistent state.
      await loadAll()
      showToast('↩ Отменено (частично — перезагрузите для полного состояния)')
    }
  }

  const pendingCount = clusters.filter(c => !c.confirmed).length
  const confirmedCount = clusters.filter(c => c.confirmed).length
  const autoUnconfirmedCount = clusters.filter(c => c.auto_confirmed && !c.confirmed).length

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
        display: 'flex', alignItems: 'center', gap: 12,
        marginBottom: 12, flexWrap: 'wrap',
      }}>
        <div style={{ flex: 1 }}>
          <ProgressBar progress={progress} />
        </div>
        {api.loading && (
          <div style={{ width: 16, height: 16, borderRadius: '50%', border: '2px solid var(--accent)', borderTopColor: 'transparent', animation: 'spin 0.6s linear infinite' }} />
        )}
        {autoUnconfirmedCount > 0 && (
          <button
            onClick={handleBulkConfirmAuto}
            className="btn"
            style={{ fontSize: 13 }}
            title="Подтвердить все авто-кластеры без ручного просмотра"
          >
            ✓ Авто ({autoUnconfirmedCount})
          </button>
        )}
        {history.length > 0 && (
          <button
            onClick={handleUndo}
            className="btn"
            style={{ fontSize: 13 }}
            title="Отменить последнее действие (Ctrl+Z)"
          >
            ↩ Отмена
          </button>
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

      {/* search bar */}
      <div style={{ marginBottom: 10 }}>
        <input
          ref={searchRef}
          type="text"
          value={searchQuery}
          onChange={e => { setSearchQuery(e.target.value); setIndex(0) }}
          placeholder="Поиск по названию… (Ctrl+F)"
          style={{
            width: '100%',
            background: 'var(--bg2)',
            border: '1px solid var(--border)',
            borderRadius: 8,
            padding: '8px 12px',
            color: 'var(--text)',
            fontSize: 13,
            outline: 'none',
            boxSizing: 'border-box',
          }}
        />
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
        {searchQuery && (
          <span style={{ marginLeft: 'auto', padding: '10px 0', fontSize: 12, color: 'var(--text-faint)' }}>
            {visible.length} результ.
          </span>
        )}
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
            {searchQuery ? (
              <div>Нет результатов для «{searchQuery}»</div>
            ) : filter === 'pending' ? (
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
