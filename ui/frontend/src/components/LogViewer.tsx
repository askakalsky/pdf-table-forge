import { useRef, useEffect, useState } from 'react'
import type { LogLine } from '../types'

interface Props {
  lines: LogLine[]
  running: boolean
}

type FilterMode = 'all' | 'errors'

function lineColor(line: string): string {
  if (/\[exit 0\]/.test(line)) return 'var(--success)'
  if (/\[exit -?\d+\]/.test(line)) return 'var(--danger)'
  if (/error|fail|exception/i.test(line)) return 'var(--danger)'
  if (/warn/i.test(line)) return 'var(--warn)'
  return 'var(--text-dim)'
}

function formatTs(ts: number | undefined): string {
  if (!ts) return ''
  const d = new Date(ts)
  const hh = String(d.getHours()).padStart(2, '0')
  const mm = String(d.getMinutes()).padStart(2, '0')
  const ss = String(d.getSeconds()).padStart(2, '0')
  return `${hh}:${mm}:${ss}`
}

export function LogViewer({ lines, running }: Props) {
  const ref = useRef<HTMLPreElement>(null)
  const [filter, setFilter] = useState<FilterMode>('all')
  const [fullscreen, setFullscreen] = useState(false)

  useEffect(() => {
    if (ref.current) {
      ref.current.scrollTop = ref.current.scrollHeight
    }
  }, [lines])

  const visible = filter === 'errors'
    ? lines.filter(l => /error|fail|exception|\[exit -?\d+\]/i.test(l.line))
    : lines

  const handleCopy = () => {
    const text = visible.map(l => {
      const ts = formatTs(l.ts)
      return ts ? `[${ts}] ${l.line}` : l.line
    }).join('\n')
    navigator.clipboard.writeText(text)
  }

  const logContent = (
    <pre
      ref={ref}
      style={{
        background: '#0a0c12',
        border: '1px solid var(--border)',
        borderRadius: 8,
        padding: '10px 14px',
        maxHeight: fullscreen ? 'calc(100vh - 120px)' : 300,
        height: fullscreen ? 'calc(100vh - 120px)' : undefined,
        overflowY: 'auto',
        fontSize: 12,
        lineHeight: 1.6,
        fontFamily: 'monospace',
        whiteSpace: 'pre-wrap',
        wordBreak: 'break-all',
        margin: 0,
      }}
    >
      {visible.length === 0 ? (
        <span style={{ color: 'var(--text-faint)' }}>
          {filter === 'errors'
            ? 'No errors found'
            : running ? 'Waiting for output…' : 'No output.'}
        </span>
      ) : (
        visible.map((item, i) => (
          <div key={i} style={{ color: lineColor(item.line) }}>
            {item.ts && (
              <span style={{ color: '#555', userSelect: 'none', marginRight: 6 }}>
                [{formatTs(item.ts)}]
              </span>
            )}
            {item.line}
          </div>
        ))
      )}
    </pre>
  )

  const toolbar = (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 8,
      marginBottom: 6,
    }}>
      <span style={{
        fontSize: 11, fontWeight: 600,
        textTransform: 'uppercase', letterSpacing: '0.08em',
        color: 'var(--text-faint)', marginRight: 4,
      }}>
        Лог
      </span>
      {running && (
        <div style={{
          width: 10, height: 10, borderRadius: '50%',
          border: '2px solid var(--accent)', borderTopColor: 'transparent',
          animation: 'spin 0.6s linear infinite',
        }} />
      )}
      <div style={{ marginLeft: 'auto', display: 'flex', gap: 4 }}>
        {/* filter toggle */}
        <button
          onClick={() => setFilter(f => f === 'errors' ? 'all' : 'errors')}
          className="btn-icon"
          title={filter === 'errors' ? 'Show all lines' : 'Show errors only'}
          style={{ fontSize: 11, color: filter === 'errors' ? 'var(--danger)' : undefined }}
        >
          ⚠
        </button>
        {/* copy */}
        <button
          onClick={handleCopy}
          className="btn-icon"
          title="Copy all visible log lines"
          disabled={visible.length === 0}
        >
          ⎘
        </button>
        {/* fullscreen */}
        <button
          onClick={() => setFullscreen(f => !f)}
          className="btn-icon"
          title={fullscreen ? 'Exit fullscreen' : 'Fullscreen log'}
        >
          {fullscreen ? '⊠' : '⊡'}
        </button>
      </div>
    </div>
  )

  if (fullscreen) {
    return (
      <div style={{
        position: 'fixed', inset: 0, zIndex: 1000,
        background: '#0a0c12', padding: 20,
        display: 'flex', flexDirection: 'column',
      }}>
        {toolbar}
        {logContent}
      </div>
    )
  }

  return (
    <div style={{ marginTop: 12 }}>
      {toolbar}
      {logContent}
    </div>
  )
}
