import { useCallback, useState } from 'react'
import type { PipelineStatus, DocFileStatus, TablePreview } from '../types'

const BASE = '/api/pipeline'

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

export interface Stage1Options {
  skip_download?: boolean
  doc?: string
}

export interface Stage2Options {
  review_pass?: boolean
  skip_validation?: boolean
  out?: string
}

export function usePipelineApi() {
  const [error, setError] = useState<string | null>(null)

  const call = useCallback(async <T>(fn: () => Promise<T>): Promise<T | null> => {
    setError(null)
    try {
      return await fn()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
      return null
    }
  }, [])

  return {
    error,
    fetchStatus: () => call(() => req<PipelineStatus>('GET', '/status')),
    fetchFiles: () => call(() => req<DocFileStatus[]>('GET', '/files')),
    runStage1: (opts: Stage1Options = {}) =>
      call(() => req<{ status: string }>('POST', '/stage1/run', opts)),
    stopStage1: () => call(() => req<{ status: string }>('POST', '/stage1/stop')),
    runStage2: (opts: Stage2Options = {}) =>
      call(() => req<{ status: string }>('POST', '/stage2/run', opts)),
    stopStage2: () => call(() => req<{ status: string }>('POST', '/stage2/stop')),
    runStage4: () =>
      call(() => req<{ status: string }>('POST', '/stage4/run', {})),
    stopStage4: () => call(() => req<{ status: string }>('POST', '/stage4/stop')),
    previewFile: (file: string) =>
      call(() => req<TablePreview>('GET', `/files/preview?file=${encodeURIComponent(file)}`)),
    downloadUrl: (file: string) =>
      `${BASE}/files/download?file=${encodeURIComponent(file)}`,
  }
}
