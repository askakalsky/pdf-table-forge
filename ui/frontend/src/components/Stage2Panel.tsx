import type { StageInfo, LogLine } from '../types'
import { LogViewer } from './LogViewer'

interface Props {
  status: StageInfo | undefined
  logLines: LogLine[]
  logRunning: boolean
  onRun: (opts: { review_pass?: boolean; skip_validation?: boolean; out?: string }) => void
  onStop: () => void
}

export function Stage2Panel({ status, logLines, logRunning, onRun, onStop }: Props) {
  const running = status?.status === 'running' || logRunning

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div>
        <h2 style={{ fontSize: 16, fontWeight: 700, marginBottom: 4 }}>
          Stage 2 — Unify
        </h2>
        <p style={{ color: 'var(--text-faint)', fontSize: 13 }}>
          Merged table images → Gemini multimodal OCR → unified_table_oneshot.md
        </p>
      </div>

      {/* controls */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
        {running ? (
          <button
            onClick={onStop}
            style={{ background: 'var(--danger)', color: '#fff', padding: '7px 16px', fontSize: 13, fontWeight: 500 }}
          >
            ■ Остановить
          </button>
        ) : (
          <>
            <button
              onClick={() => onRun({})}
              style={{ background: 'var(--accent)', color: '#fff', padding: '7px 16px', fontSize: 13, fontWeight: 500 }}
            >
              ▶ Запустить
            </button>
            <button
              onClick={() => onRun({ review_pass: true })}
              className="btn"
              style={{ padding: '7px 14px', fontSize: 13, fontWeight: 500, background: 'var(--bg2)', color: 'var(--text)' }}
            >
              ▶ + Review pass
            </button>
            <button
              onClick={() => onRun({ skip_validation: true })}
              className="btn"
              style={{ padding: '7px 14px', fontSize: 13, fontWeight: 500, background: 'var(--bg2)', color: 'var(--text)' }}
            >
              ▶ Skip validation
            </button>
          </>
        )}

        {status && status.files !== undefined && (
          <span style={{ fontSize: 13, color: 'var(--text-faint)' }}>
            {status.files} unified files
          </span>
        )}
      </div>

      <LogViewer lines={logLines} running={logRunning} />
    </div>
  )
}
