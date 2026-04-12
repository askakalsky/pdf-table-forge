import { useState, useEffect } from 'react'
import type { LogLine } from '../types'

/**
 * Opens an SSE connection to /api/pipeline/logs whenever `runKey` changes
 * (and is > 0). Accumulates up to 500 log lines, then closes on "done".
 */
export function useLogStream(runKey: number) {
  const [lines, setLines] = useState<LogLine[]>([])
  const [running, setRunning] = useState(false)

  useEffect(() => {
    if (runKey === 0) return

    setLines([])
    setRunning(true)

    const es = new EventSource('/api/pipeline/logs')

    es.onmessage = (e: MessageEvent<string>) => {
      const data = e.data.trim()
      if (!data || data.startsWith(':')) return
      const item: LogLine = JSON.parse(data)
      setLines(prev => [...prev.slice(-499), item])
      if (item.done) {
        setRunning(false)
        es.close()
      }
    }

    es.onerror = () => {
      setRunning(false)
      es.close()
    }

    return () => es.close()
  }, [runKey])

  return { lines, running }
}
