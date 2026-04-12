import type { Progress } from '../types'

interface Props { progress: Progress | null }

export function ProgressBar({ progress }: Props) {
  if (!progress) return null
  const { total, confirmed, auto_confirmed, pending, pct } = progress

  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
      {/* bar */}
      <div style={{ flex: 1, height: 6, background: 'var(--bg3)', borderRadius: 99, overflow: 'hidden' }}>
        <div style={{
          height: '100%',
          width: `${pct}%`,
          background: pct === 100 ? 'var(--success)' : 'var(--accent)',
          borderRadius: 99,
          transition: 'width 300ms ease',
        }} />
      </div>

      {/* stats */}
      <div style={{ display: 'flex', gap: 20, whiteSpace: 'nowrap', color: 'var(--text-dim)', fontSize: 13 }}>
        <span>
          <span style={{ color: 'var(--text)', fontWeight: 600 }}>{confirmed}</span>
          /{total} готово
        </span>
        <span style={{ color: 'var(--text-faint)' }}>
          авто: {auto_confirmed}
        </span>
        <span style={{ color: pending > 0 ? 'var(--warn)' : 'var(--success)', fontWeight: 600 }}>
          {pending > 0 ? `${pending} ожидает` : '✓ всё проверено'}
        </span>
        <span style={{ color: 'var(--accent)', fontWeight: 700 }}>{pct}%</span>
      </div>
    </div>
  )
}
