import type { StageInfo, LogLine } from '../types'
import { LogViewer } from './LogViewer'

interface Props {
  status: StageInfo | undefined
  logLines: LogLine[]
  logRunning: boolean
  onRun: () => void
  onStop: () => void
}

export function Stage4Panel({ status, logLines, logRunning, onRun, onStop }: Props) {
  const running = status?.status === 'running' || logRunning
  const nameMapReady = status?.name_map_ready === true
  const filesCount = status?.files ?? 0

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div>
        <h2 style={{ fontSize: 16, fontWeight: 700, marginBottom: 4 }}>
          Stage 4 — Export
        </h2>
        <p style={{ color: 'var(--text-faint)', fontSize: 13 }}>
          Apply name_map.json to unified tables → *_normalized.md
        </p>
      </div>

      {/* controls */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
        {!nameMapReady && (
          <div style={{ fontSize: 13, color: 'var(--warn)' }}>
            ⚠ Сначала экспортируйте name_map.json (Stage 3 → Экспорт JSON)
          </div>
        )}

        {running ? (
          <button
            onClick={onStop}
            style={{ background: 'var(--danger)', color: '#fff', padding: '7px 16px', fontSize: 13, fontWeight: 500 }}
          >
            ■ Остановить
          </button>
        ) : (
          <button
            onClick={onRun}
            disabled={!nameMapReady}
            style={{
              background: nameMapReady ? 'var(--accent)' : 'var(--bg3)',
              color: nameMapReady ? '#fff' : 'var(--text-faint)',
              padding: '7px 16px', fontSize: 13, fontWeight: 500,
              cursor: nameMapReady ? 'pointer' : 'not-allowed',
            }}
          >
            ▶ Применить map
          </button>
        )}

        {filesCount > 0 && (
          <span style={{ fontSize: 13, color: 'var(--success)' }}>
            ✓ {filesCount} normalized files
          </span>
        )}
      </div>

      {filesCount > 0 && (
        <div style={{ background: 'var(--bg2)', border: '1px solid var(--border)', borderRadius: 10, padding: 16 }}>
          <div style={{ fontSize: 11, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.08em', color: 'var(--text-faint)', marginBottom: 8 }}>
            Результаты
          </div>
          <p style={{ fontSize: 13, color: 'var(--text-dim)' }}>
            {filesCount} normalized file{filesCount > 1 ? 's' : ''} ready in{' '}
            <code style={{ fontSize: 12, color: 'var(--text-dim)', background: 'var(--bg3)', padding: '1px 6px', borderRadius: 4 }}>
              output/_unified/
            </code>
          </p>
        </div>
      )}

      <LogViewer lines={logLines} running={logRunning} />
    </div>
  )
}
