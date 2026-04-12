import type { PipelineStatus, StageInfo } from '../types'

type NavStage = 'overview' | 1 | 2 | 3 | 4 | 'files' | 'settings'

interface Props {
  activeStage: NavStage
  onSelect: (s: NavStage) => void
  status: PipelineStatus | null
}

const STAGES: { id: 1 | 2 | 3 | 4; label: string; desc: string }[] = [
  { id: 1, label: 'Extract', desc: 'PDF → tables' },
  { id: 2, label: 'Unify', desc: 'Tables → Gemini' },
  { id: 3, label: 'Review', desc: 'Human validation' },
  { id: 4, label: 'Export', desc: 'Apply name map' },
]

function StatusIcon({ info }: { info: StageInfo | undefined }) {
  if (!info) return <span style={{ color: 'var(--text-faint)' }}>○</span>
  if (info.status === 'running') return (
    <div style={{
      width: 12, height: 12, borderRadius: '50%',
      border: '2px solid var(--accent)', borderTopColor: 'transparent',
      animation: 'spin 0.6s linear infinite', flexShrink: 0,
    }} />
  )
  if (info.status === 'done') return <span style={{ color: 'var(--success)' }}>✓</span>
  return <span style={{ color: 'var(--text-faint)' }}>○</span>
}

function subLabel(id: 1 | 2 | 3 | 4, info: StageInfo | undefined): string {
  if (!info) return ''
  if (id === 1 && info.docs_total !== undefined)
    return `${info.docs_done ?? 0}/${info.docs_total} docs`
  if (id === 2 && info.files !== undefined)
    return `${info.files} files`
  if (id === 3 && info.total !== undefined)
    return info.pending ? `${info.pending} pending` : `${info.total} done`
  if (id === 4 && info.files !== undefined)
    return `${info.files} normalized`
  return ''
}

function NavItem({
  label, active, onClick, icon, sub,
}: {
  label: string
  active: boolean
  onClick: () => void
  icon?: React.ReactNode
  sub?: string
}) {
  return (
    <button
      onClick={onClick}
      style={{
        background: active ? 'var(--bg3)' : 'transparent',
        color: active ? 'var(--text)' : 'var(--text-dim)',
        borderRadius: 0,
        padding: '10px 16px',
        textAlign: 'left',
        display: 'flex',
        flexDirection: 'column',
        gap: 2,
        borderLeft: `3px solid ${active ? 'var(--accent)' : 'transparent'}`,
        transition: 'background var(--transition)',
        width: '100%',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        {icon && <span style={{ fontSize: 13 }}>{icon}</span>}
        <span style={{ fontSize: 13, fontWeight: active ? 600 : 400 }}>{label}</span>
      </div>
      {sub && (
        <div style={{ fontSize: 11, color: 'var(--text-faint)', paddingLeft: icon ? 21 : 0 }}>
          {sub}
        </div>
      )}
    </button>
  )
}

function Divider() {
  return <div style={{ height: 1, background: 'var(--border)', margin: '6px 0' }} />
}

export function StageNav({ activeStage, onSelect, status }: Props) {
  return (
    <nav style={{
      width: 200,
      flexShrink: 0,
      background: 'var(--bg2)',
      borderRight: '1px solid var(--border)',
      display: 'flex',
      flexDirection: 'column',
      padding: '0 0 16px',
    }}>
      {/* logo */}
      <div style={{
        padding: '18px 16px 14px',
        fontSize: 14,
        fontWeight: 700,
        color: 'var(--accent)',
        borderBottom: '1px solid var(--border)',
        marginBottom: 8,
      }}>
        pdf-table-forge
      </div>

      {/* overview */}
      <NavItem
        label="Overview"
        active={activeStage === 'overview'}
        onClick={() => onSelect('overview')}
        icon="◉"
      />

      <Divider />

      {/* pipeline stages */}
      {STAGES.map(({ id, label, desc }) => {
        const info = status?.[`stage${id}` as keyof PipelineStatus]
        const active = activeStage === id
        return (
          <button
            key={id}
            onClick={() => onSelect(id)}
            style={{
              background: active ? 'var(--bg3)' : 'transparent',
              color: active ? 'var(--text)' : 'var(--text-dim)',
              borderRadius: 0,
              padding: '10px 16px',
              textAlign: 'left',
              display: 'flex',
              flexDirection: 'column',
              gap: 2,
              borderLeft: `3px solid ${active ? 'var(--accent)' : 'transparent'}`,
              transition: 'background var(--transition)',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <StatusIcon info={info} />
              <span style={{ fontSize: 13, fontWeight: active ? 600 : 400 }}>
                {id}. {label}
              </span>
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-faint)', paddingLeft: 20 }}>
              {subLabel(id, info) || desc}
            </div>
          </button>
        )
      })}

      <Divider />

      {/* files + settings */}
      <NavItem
        label="Files"
        active={activeStage === 'files'}
        onClick={() => onSelect('files')}
        icon="📁"
      />
      <NavItem
        label="Settings"
        active={activeStage === 'settings'}
        onClick={() => onSelect('settings')}
        icon="⚙"
      />
    </nav>
  )
}
