import { useState, useCallback } from 'react'
import type { Cluster, Progress } from '../types'

const BASE = '/api'

async function req<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch(BASE + path, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : {},
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) {
    const err = await res.text()
    throw new Error(err)
  }
  return res.json()
}

export function useApi() {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const call = useCallback(async <T>(fn: () => Promise<T>): Promise<T | null> => {
    setLoading(true)
    setError(null)
    try {
      return await fn()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      return null
    } finally {
      setLoading(false)
    }
  }, [])

  return {
    loading,
    error,
    fetchClusters: () => call(() => req<Cluster[]>('GET', '/clusters')),
    fetchProgress: () => call(() => req<Progress>('GET', '/progress')),
    confirm: (id: number, canonical: string, names: string[]) =>
      call(() => req<{ cluster: Cluster; new_clusters: Cluster[] }>('POST', `/clusters/${id}/confirm`, { canonical, names })),
    skip: (id: number) =>
      call(() => req<Cluster>('POST', `/clusters/${id}/skip`)),
    merge: (sourceId: number, targetId: number) =>
      call(() => req<Cluster>('POST', '/clusters/merge', { source_id: sourceId, target_id: targetId })),
    split: (id: number, name: string) =>
      call(() => req<{ original: Cluster; new: Cluster }>('POST', `/clusters/${id}/split`, { name })),
    exportMap: () =>
      call(() => req<{ path: string; entries: number }>('POST', '/export')),
    bulkSkip: (ids: number[]) =>
      call(() => req<{ updated: Cluster[] }>('POST', '/clusters/bulk-skip', { ids })),
    restoreCluster: (id: number, canonical: string, names: string[], confirmed: boolean) =>
      call(() => req<Cluster>('POST', `/clusters/${id}/restore`, { canonical, names, confirmed })),
    deleteCluster: (id: number) =>
      call(() => req<{ deleted: number }>('DELETE', `/clusters/${id}`)),
  }
}
