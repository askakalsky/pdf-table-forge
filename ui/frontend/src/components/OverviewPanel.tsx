import { useState, useEffect } from 'react'
import type { PipelineStatus, StageInfo } from '../types'

type NavStage = 'overview' | 1 | 2 | 3 | 4 | 'files' | 'settings'

interface Props {
  status: PipelineStatus | null
  onNavigate: (stage: NavStage) => void
}

interface HealthState {
  ok: boolean
  clusters: number
  checking: boolean
}

function stageCard(
  id: 1 | 2 | 3 | 4,
  label: string,
  info: StageInfo | undefined,
  onClick: () => void,
) {
  const s = info?.status ?? 'idle'
  const borderColor =
    s === 'done' ? 'var(--success)' :
    s === 'running' ? 'var(--accent)' :
    'var(--border)'
  const badgeColor =
    s === 'done' ? 'var(--success)' :
    s === 'running' ? 'var(--accent)' :
    'var(--text-faint)'

  let subtitle = ''
  if (id === 1 && info?.docs_total !== undefined)
    subtitle = `${info.docs_done ?? 0}/${info.docs_total} docs`
  else if (id === 2 && info?.files !== undefined)
    subtitle = `${info.files} file${info.files === 1 ? '' : 's'}`
  else if (id === 3 && info?.total !== undefined)
    subtitle = info.pending ? `${info.pending} pending` : `${info.total} confirmed`
  else if (id === 4 && info?.files !== undefined)
    subtitle = `${info.files} normalized`

  return (
    <button
      key={id}
      onClick={onClick}
      style={{
        background: 'var(--bg2)',
        border: `1px solid ${borderColor}`,
        borderRadius: 10,
        padding: '16px 20px',
        cursor: 'pointer',
        textAlign: 'left',
        minWidth: 130,
        flex: 1,
        transition: 'border-color var(--transition), background var(--transition)',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 6 }}>
        <span style={{ fontSize: 12, color: 'var(--text-faint)', fontWeight: 500 }}>
          STAGE {id}
        </span>
        {s === 'running' ? (
          <div style={{
            width: 10, height: 10, borderRadius: '50%',
            border: '2px solid var(--accent)', borderTopColor: 'transparent',
            animation: 'spin 0.6s linear infinite',
          }} />
        ) : (
          <span style={{ color: badgeColor, fontSize: 13 }}>
            {s === 'done' ? '✓' : '○'}
          </span>
        )}
      </div>
      <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--text)', marginBottom: 4 }}>
        {label}
      </div>
      <div style={{ fontSize: 12, color: 'var(--text-faint)', minHeight: 16 }}>
        {subtitle}
      </div>
    </button>
  )
}

function firstPendingStage(status: PipelineStatus | null): 1 | 2 | 3 | 4 | null {
  if (!status) return 1
  if (status.stage1.status !== 'done') return 1
  if (status.stage2.status !== 'done') return 2
  if (status.stage3.status !== 'done') return 3
  if (status.stage4.status !== 'done') return 4
  return null
}

export function OverviewPanel({ status, onNavigate }: Props) {
  const [health, setHealth] = useState<HealthState>({ ok: true, clusters: 0, checking: false })

  const checkHealth = async () => {
    setHealth(h => ({ ...h, checking: true }))
    try {
      const res = await fetch('/api/health')
      if (res.ok) {
        const data = await res.json()
        setHealth({ ok: true, clusters: data.clusters, checking: false })
      } else {
        setHealth({ ok: false, clusters: 0, checking: false })
      }
    } catch {
      setHealth({ ok: false, clusters: 0, checking: false })
    }
  }

  useEffect(() => {
    checkHealth()
    const id = setInterval(checkHealth, 10_000)
    return () => clearInterval(id)
  }, [])

  const nextStage = firstPendingStage(status)
  const allDone = nextStage === null

  return (
    <div style={{ maxWidth: 720 }}>
      {/* title + connection indicator */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 28 }}>
        <div>
          <h2 style={{ margin: 0, fontSize: 20, fontWeight: 700, color: 'var(--text)' }}>
            Pipeline Overview
          </h2>
          <div style={{ fontSize: 13, color: 'var(--text-faint)', marginTop: 4 }}>
            PDF → OCR → Gemini → Human review → Normalized Markdown
          </div>
        </div>
        <div style={{
          display: 'flex', alignItems: 'center', gap: 6,
          fontSize: 12, color: health.ok ? 'var(--success)' : '#ef4444',
          background: 'var(--bg2)', border: '1px solid var(--border)',
          borderRadius: 20, padding: '4px 10px',
        }}>
          <div style={{
            width: 7, height: 7, borderRadius: '50%',
            background: health.checking ? 'var(--text-faint)' :
              health.ok ? 'var(--success)' : '#ef4444',
          }} />
          {health.checking ? 'checking…' : health.ok ? 'backend connected' : 'backend offline'}
        </div>
      </div>

      {/* stage cards + arrows */}
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 28 }}>
        {stageCard(1, 'Extract', status?.stage1, () => onNavigate(1))}
        <div style={{ color: 'var(--text-faint)', fontSize: 18, flexShrink: 0 }}>→</div>
        {stageCard(2, 'Unify', status?.stage2, () => onNavigate(2))}
        <div style={{ color: 'var(--text-faint)', fontSize: 18, flexShrink: 0 }}>→</div>
        {stageCard(3, 'Review', status?.stage3, () => onNavigate(3))}
        <div style={{ color: 'var(--text-faint)', fontSize: 18, flexShrink: 0 }}>→</div>
        {stageCard(4, 'Export', status?.stage4, () => onNavigate(4))}
      </div>

      {/* continue / done banner */}
      {allDone ? (
        <div style={{
          background: '#22c55e18', border: '1px solid var(--success)',
          borderRadius: 10, padding: '16px 20px',
          display: 'flex', alignItems: 'center', gap: 16,
        }}>
          <span style={{ fontSize: 28 }}>🎉</span>
          <div>
            <div style={{ fontSize: 15, fontWeight: 600, color: 'var(--success)' }}>
              All stages complete!
            </div>
            <div style={{ fontSize: 13, color: 'var(--text-faint)', marginTop: 2 }}>
              Normalized tables are ready in <code>output/_unified/</code>
            </div>
          </div>
        </div>
      ) : (
        <button
          onClick={() => nextStage && onNavigate(nextStage)}
          style={{
            background: 'var(--accent)', color: '#000',
            padding: '10px 24px', fontWeight: 600, fontSize: 14,
            borderRadius: 8, display: 'inline-flex', alignItems: 'center', gap: 8,
          }}
        >
          Continue → Stage {nextStage}
        </button>
      )}

      {/* cluster count hint */}
      {health.ok && health.clusters > 0 && (
        <div style={{ marginTop: 20, fontSize: 13, color: 'var(--text-faint)' }}>
          Stage 3: <strong style={{ color: 'var(--text)' }}>{health.clusters}</strong> clusters loaded in memory
        </div>
      )}
    </div>
  )
}
