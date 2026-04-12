import { useState, useEffect } from 'react'
import type { StageInfo, DocFileStatus, LogLine } from '../types'
import { usePipelineApi } from '../hooks/usePipelineApi'
import { LogViewer } from './LogViewer'

interface Props {
  status: StageInfo | undefined
  logLines: LogLine[]
  logRunning: boolean
  onRun: (opts: { skip_download?: boolean; doc?: string }) => void
  onStop: () => void
}

export function Stage1Panel({ status, logLines, logRunning, onRun, onStop }: Props) {
  const pipeApi = usePipelineApi()
  const [docs, setDocs] = useState<DocFileStatus[]>([])
  const [skipDownload, setSkipDownload] = useState(false)

  useEffect(() => {
    pipeApi.fetchFiles().then(f => { if (f) setDocs(f) })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const running = status?.status === 'running' || logRunning

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div>
        <h2 style={{ fontSize: 16, fontWeight: 700, marginBottom: 4 }}>
          Stage 1 — Extract
        </h2>
        <p style={{ color: 'var(--text-faint)', fontSize: 13 }}>
          PDFs → MinerU OCR → table images → merged .md per document
        </p>
      </div>

      {/* controls */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
        <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, cursor: 'pointer' }}>
          <input
            type="checkbox"
            checked={skipDownload}
            onChange={e => setSkipDownload(e.target.checked)}
            style={{ accentColor: 'var(--accent)' }}
          />
          Пропустить скачивание (--skip-download)
        </label>

        {running ? (
          <button
            onClick={onStop}
            style={{ background: 'var(--danger)', color: '#fff', padding: '7px 16px', fontSize: 13, fontWeight: 500 }}
          >
            ■ Остановить
          </button>
        ) : (
          <button
            onClick={() => onRun({ skip_download: skipDownload })}
            style={{ background: 'var(--accent)', color: '#fff', padding: '7px 16px', fontSize: 13, fontWeight: 500 }}
          >
            ▶ Запустить
          </button>
        )}

        {status && (
          <span style={{ fontSize: 13, color: 'var(--text-faint)' }}>
            {status.docs_done ?? 0} / {status.docs_total ?? 0} docs done
          </span>
        )}
      </div>

      {/* document list */}
      {docs.length > 0 && (
        <div style={{ background: 'var(--bg2)', border: '1px solid var(--border)', borderRadius: 10, overflow: 'hidden' }}>
          <div style={{ padding: '10px 16px', borderBottom: '1px solid var(--border)', fontSize: 11, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.08em', color: 'var(--text-faint)' }}>
            Документы ({docs.length})
          </div>
          <div style={{ display: 'flex', flexDirection: 'column' }}>
            {docs.map((doc, i) => (
              <div key={doc.name} style={{
                display: 'flex', alignItems: 'center', gap: 12,
                padding: '8px 16px',
                borderTop: i > 0 ? '1px solid var(--border)' : undefined,
                fontSize: 13,
              }}>
                <span style={{ flex: 1, color: 'var(--text)' }}>{doc.name}</span>
                <span style={{ color: 'var(--text-faint)', fontSize: 12 }}>
                  {doc.image_count > 0 ? `${doc.image_count} img` : '—'}
                </span>
                <span style={{ fontSize: 12, color: doc.has_pdf ? 'var(--text-dim)' : 'var(--text-faint)' }}>
                  {doc.has_pdf ? '📄 PDF' : 'no PDF'}
                </span>
                <span style={{ fontSize: 12, fontWeight: 600, color: doc.is_merged ? 'var(--success)' : 'var(--text-faint)' }}>
                  {doc.is_merged ? '✓ merged' : '○'}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      <LogViewer lines={logLines} running={logRunning} />
    </div>
  )
}
