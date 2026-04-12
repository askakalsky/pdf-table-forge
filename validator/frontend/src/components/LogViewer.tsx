import { useRef, useEffect } from 'react'
import type { LogLine } from '../types'

interface Props {
  lines: LogLine[]
  running: boolean
}

function lineColor(line: string): string {
  if (/\[exit 0\]/.test(line)) return 'var(--success)'
  if (/\[exit -?\d+\]/.test(line)) return 'var(--danger)'
  if (/error|fail|exception/i.test(line)) return 'var(--danger)'
  if (/warn/i.test(line)) return 'var(--warn)'
  return 'var(--text-dim)'
}

export function LogViewer({ lines, running }: Props) {
  const ref = useRef<HTMLPreElement>(null)

  useEffect(() => {
    if (ref.current) {
      ref.current.scrollTop = ref.current.scrollHeight
    }
  }, [lines])

  return (
    <div style={{ marginTop: 12 }}>
      <div style={{
        display: 'flex', alignItems: 'center', gap: 8,
        marginBottom: 6, fontSize: 11, fontWeight: 600,
        textTransform: 'uppercase', letterSpacing: '0.08em',
        color: 'var(--text-faint)',
      }}>
        <span>Лог</span>
        {running && (
          <div style={{
            width: 10, height: 10, borderRadius: '50%',
            border: '2px solid var(--accent)', borderTopColor: 'transparent',
            animation: 'spin 0.6s linear infinite',
          }} />
        )}
      </div>
      <pre
        ref={ref}
        style={{
          background: '#0a0c12',
          border: '1px solid var(--border)',
          borderRadius: 8,
          padding: '10px 14px',
          maxHeight: 300,
          overflowY: 'auto',
          fontSize: 12,
          lineHeight: 1.6,
          fontFamily: 'monospace',
          whiteSpace: 'pre-wrap',
          wordBreak: 'break-all',
        }}
      >
        {lines.length === 0 ? (
          <span style={{ color: 'var(--text-faint)' }}>
            {running ? 'Ожидание вывода…' : 'Нет вывода.'}
          </span>
        ) : (
          lines.map((item, i) => (
            <div key={i} style={{ color: lineColor(item.line) }}>
              {item.line}
            </div>
          ))
        )}
      </pre>
    </div>
  )
}
