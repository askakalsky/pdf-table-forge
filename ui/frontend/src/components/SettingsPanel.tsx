import { useState, useEffect } from 'react'

interface Settings {
  similarity_threshold: number
  auto_confirm_threshold: number
  gemini_key_count: number
  gdrive_url: string
}

async function apiReq<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await fetch('/api' + path, {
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

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div style={{
      background: 'var(--bg2)', border: '1px solid var(--border)',
      borderRadius: 10, padding: '20px 24px', marginBottom: 16,
    }}>
      <h3 style={{ margin: '0 0 16px', fontSize: 14, fontWeight: 600, color: 'var(--text)' }}>
        {title}
      </h3>
      {children}
    </div>
  )
}

function SliderRow({
  label, value, min, max, onChange, hint,
}: {
  label: string; value: number; min: number; max: number
  onChange: (v: number) => void; hint?: string
}) {
  return (
    <div style={{ marginBottom: 16 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
        <span style={{ fontSize: 13, color: 'var(--text)' }}>{label}</span>
        <span style={{ fontSize: 13, fontWeight: 600, color: 'var(--accent)' }}>{value}%</span>
      </div>
      <input
        type="range"
        min={min} max={max} value={value}
        onChange={e => onChange(Number(e.target.value))}
        style={{ width: '100%', accentColor: 'var(--accent)' }}
      />
      {hint && <div style={{ fontSize: 11, color: 'var(--text-faint)', marginTop: 4 }}>{hint}</div>}
    </div>
  )
}

export function SettingsPanel() {
  const [settings, setSettings] = useState<Settings | null>(null)
  const [simThr, setSimThr] = useState(82)
  const [autoThr, setAutoThr] = useState(96)
  const [saving, setSaving] = useState(false)
  const [saveMsg, setSaveMsg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiReq<Settings>('GET', '/settings')
      .then(s => {
        setSettings(s)
        setSimThr(s.similarity_threshold)
        setAutoThr(s.auto_confirm_threshold)
      })
      .catch(e => setError(String(e)))
  }, [])

  const handleSaveThresholds = async () => {
    if (autoThr < simThr) {
      setError('Auto-confirm threshold must be ≥ similarity threshold')
      return
    }
    setSaving(true)
    setError(null)
    try {
      const res = await apiReq<{ ok: boolean; clusters_reloaded: number }>(
        'POST', '/settings/thresholds',
        { similarity: simThr, auto_confirm: autoThr }
      )
      setSaveMsg(`✓ Saved — ${res.clusters_reloaded} clusters reloaded`)
      setTimeout(() => setSaveMsg(null), 3000)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setSaving(false)
    }
  }

  const dirty = settings && (simThr !== settings.similarity_threshold || autoThr !== settings.auto_confirm_threshold)

  return (
    <div style={{ maxWidth: 560 }}>
      <h2 style={{ margin: '0 0 24px', fontSize: 18, fontWeight: 700, color: 'var(--text)' }}>
        Settings
      </h2>

      {error && (
        <div style={{
          background: '#ef444418', border: '1px solid #ef4444',
          borderRadius: 8, padding: '10px 14px', marginBottom: 16,
          fontSize: 13, color: '#ef4444',
          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        }}>
          {error}
          <button onClick={() => setError(null)} style={{ background: 'none', color: '#ef4444', padding: 0 }}>✕</button>
        </div>
      )}

      {/* Clustering thresholds */}
      <Section title="Clustering Thresholds">
        <SliderRow
          label="Similarity threshold"
          value={simThr}
          min={50} max={99}
          onChange={setSimThr}
          hint="Pairs above this score are merged into one cluster"
        />
        <SliderRow
          label="Auto-confirm threshold"
          value={autoThr}
          min={simThr} max={100}
          onChange={v => setAutoThr(Math.max(v, simThr))}
          hint="Clusters with all pairs above this score are auto-confirmed"
        />
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <button
            onClick={handleSaveThresholds}
            disabled={saving || !dirty}
            className="btn-accent"
            style={{ opacity: (saving || !dirty) ? 0.5 : 1 }}
          >
            {saving ? 'Saving…' : 'Save & Recalculate'}
          </button>
          {saveMsg && <span style={{ fontSize: 13, color: 'var(--success)' }}>{saveMsg}</span>}
          {dirty && !saving && (
            <span style={{ fontSize: 12, color: 'var(--text-faint)' }}>Unsaved changes</span>
          )}
        </div>
      </Section>

      {/* API keys info */}
      <Section title="Gemini API">
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <span style={{ fontSize: 13, color: 'var(--text)' }}>
            Keys configured:
          </span>
          <span style={{
            fontSize: 13, fontWeight: 600,
            color: (settings?.gemini_key_count ?? 0) > 0 ? 'var(--success)' : '#ef4444',
          }}>
            {settings?.gemini_key_count ?? '—'}
          </span>
        </div>
        <div style={{ fontSize: 12, color: 'var(--text-faint)', marginTop: 8 }}>
          Edit <code>GEMINI_API_KEY=key1,key2,key3</code> in <code>.env</code> to add or rotate keys.
          On quota errors (429) the client automatically rotates to the next key.
        </div>
      </Section>

      {/* Google Drive */}
      <Section title="Google Drive">
        <div style={{ fontSize: 13, color: 'var(--text)', marginBottom: 8 }}>
          Folder URL:
        </div>
        <div style={{
          fontSize: 12, color: 'var(--text-faint)',
          background: 'var(--bg3)', borderRadius: 6, padding: '8px 10px',
          fontFamily: 'monospace', wordBreak: 'break-all',
        }}>
          {settings?.gdrive_url || '(not configured)'}
        </div>
        <div style={{ fontSize: 12, color: 'var(--text-faint)', marginTop: 8 }}>
          Edit <code>GDRIVE_FOLDER_URL</code> in <code>.env</code> to change the source folder.
        </div>
      </Section>
    </div>
  )
}
