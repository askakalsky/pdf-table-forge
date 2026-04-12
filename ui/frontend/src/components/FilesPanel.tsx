import { useState, useEffect, useRef, useCallback, DragEvent } from 'react'
import type { DocFileStatus, TablePreview } from '../types'
import { usePipelineApi } from '../hooks/usePipelineApi'

interface FileEntry {
  name: string
  size: number
  modified: number
  suffix: string
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function formatDate(ts: number): string {
  return new Date(ts * 1000).toLocaleDateString('uk-UA', {
    day: '2-digit', month: '2-digit', year: '2-digit',
    hour: '2-digit', minute: '2-digit',
  })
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

export function FilesPanel() {
  const pipeApi = usePipelineApi()

  const [docFiles, setDocFiles] = useState<DocFileStatus[]>([])
  const [unifiedFiles, setUnifiedFiles] = useState<FileEntry[]>([])
  const [selectedUnified, setSelectedUnified] = useState<string | null>(null)
  const [preview, setPreview] = useState<TablePreview | null>(null)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [isDragging, setIsDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [uploadMsg, setUploadMsg] = useState<string | null>(null)
  const [deleteConfirm, setDeleteConfirm] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  const loadAll = useCallback(async () => {
    const [docs, files] = await Promise.all([
      pipeApi.fetchFiles(),
      apiReq<FileEntry[]>('GET', '/files/list').catch(() => [] as FileEntry[]),
    ])
    if (docs) setDocFiles(docs)
    setUnifiedFiles(files)
  }, [pipeApi])

  useEffect(() => { loadAll() }, [loadAll])

  const handleSelectUnified = async (name: string) => {
    setSelectedUnified(name)
    setPreview(null)
    if (!name.endsWith('.md')) return
    setPreviewLoading(true)
    const p = await pipeApi.previewFile(name)
    setPreview(p)
    setPreviewLoading(false)
  }

  const doUpload = async (file: File, docName: string) => {
    setUploading(true)
    setUploadMsg(null)
    setError(null)
    try {
      const form = new FormData()
      form.append('file', file)
      form.append('doc_name', docName)
      const res = await fetch('/api/files/upload', { method: 'POST', body: form })
      if (!res.ok) throw new Error(await res.text())
      setUploadMsg(`✓ Загружено: ${file.name} → ${docName}/`)
      setTimeout(() => setUploadMsg(null), 3000)
      await loadAll()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setUploading(false)
    }
  }

  const handleFilePick = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file) return
    const docName = file.name.replace(/\.pdf$/i, '')
    await doUpload(file, docName)
    e.target.value = ''
  }

  const handleDrop = async (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setIsDragging(false)
    const file = e.dataTransfer.files[0]
    if (!file?.name.toLowerCase().endsWith('.pdf')) {
      setError('Only PDF files are supported')
      return
    }
    const docName = file.name.replace(/\.pdf$/i, '')
    await doUpload(file, docName)
  }

  const handleDeleteDoc = async (name: string) => {
    if (deleteConfirm !== name) {
      setDeleteConfirm(name)
      return
    }
    setDeleteConfirm(null)
    try {
      await apiReq('DELETE', `/files/input/${encodeURIComponent(name)}`)
      await loadAll()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  const colStyle: React.CSSProperties = {
    flex: 1,
    background: 'var(--bg2)',
    border: '1px solid var(--border)',
    borderRadius: 10,
    overflow: 'hidden',
    display: 'flex',
    flexDirection: 'column',
    minWidth: 0,
  }

  const colHeader: React.CSSProperties = {
    padding: '10px 14px',
    fontSize: 12,
    fontWeight: 600,
    color: 'var(--text-faint)',
    borderBottom: '1px solid var(--border)',
    letterSpacing: '0.05em',
    flexShrink: 0,
  }

  const colBody: React.CSSProperties = {
    flex: 1,
    overflow: 'auto',
    padding: '6px 0',
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', gap: 12 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexShrink: 0 }}>
        <h2 style={{ margin: 0, fontSize: 18, fontWeight: 700, color: 'var(--text)' }}>Files</h2>
        {error && (
          <div style={{ fontSize: 13, color: '#ef4444', background: '#ef444418', border: '1px solid #ef4444', borderRadius: 6, padding: '4px 10px' }}>
            {error} <button onClick={() => setError(null)} style={{ marginLeft: 6, color: '#ef4444', background: 'none', padding: 0, fontSize: 12 }}>✕</button>
          </div>
        )}
        {uploadMsg && (
          <div style={{ fontSize: 13, color: 'var(--success)', background: '#22c55e18', border: '1px solid var(--success)', borderRadius: 6, padding: '4px 10px' }}>
            {uploadMsg}
          </div>
        )}
      </div>

      <div style={{ flex: 1, display: 'flex', gap: 12, overflow: 'hidden' }}>

        {/* ── Left: Input PDFs ─────────────────────────────────────── */}
        <div style={colStyle}>
          <div style={colHeader}>INPUT PDFs</div>
          <div style={colBody}>
            {docFiles.length === 0 ? (
              <div style={{ padding: '24px 14px', color: 'var(--text-faint)', fontSize: 13, textAlign: 'center' }}>
                No documents yet
              </div>
            ) : docFiles.map(doc => (
              <div
                key={doc.name}
                style={{
                  padding: '8px 14px',
                  display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between',
                  gap: 8,
                  borderBottom: '1px solid var(--border)',
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: 13, color: 'var(--text)', fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {doc.name}
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--text-faint)', marginTop: 2 }}>
                    {doc.has_pdf ? '📄 PDF' : '—'}
                    {doc.image_count > 0 ? ` · ${doc.image_count} imgs` : ''}
                    {doc.is_merged ? ' · ✓ merged' : ''}
                  </div>
                </div>
                <button
                  onClick={() => handleDeleteDoc(doc.name)}
                  className="btn-icon"
                  title={deleteConfirm === doc.name ? 'Click again to confirm delete' : 'Delete document'}
                  style={{ color: deleteConfirm === doc.name ? '#ef4444' : undefined, flexShrink: 0 }}
                >
                  {deleteConfirm === doc.name ? '⚠' : '✕'}
                </button>
              </div>
            ))}
          </div>

          {/* drag & drop zone */}
          <div
            onDragOver={e => { e.preventDefault(); setIsDragging(true) }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            style={{
              margin: 10,
              borderRadius: 8,
              border: `2px dashed ${isDragging ? 'var(--accent)' : 'var(--border)'}`,
              background: isDragging ? '#7c3aed18' : 'transparent',
              padding: '12px 8px',
              textAlign: 'center',
              fontSize: 12,
              color: 'var(--text-faint)',
              cursor: 'pointer',
              transition: 'border-color var(--transition), background var(--transition)',
              flexShrink: 0,
            }}
          >
            {uploading ? 'Uploading…' : '+ Drop PDF or click'}
          </div>
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf"
            style={{ display: 'none' }}
            onChange={handleFilePick}
          />
        </div>

        {/* ── Center: Unified files ─────────────────────────────────── */}
        <div style={colStyle}>
          <div style={colHeader}>UNIFIED FILES</div>
          <div style={colBody}>
            {unifiedFiles.length === 0 ? (
              <div style={{ padding: '24px 14px', color: 'var(--text-faint)', fontSize: 13, textAlign: 'center' }}>
                No files yet
              </div>
            ) : unifiedFiles.map(f => (
              <button
                key={f.name}
                onClick={() => handleSelectUnified(f.name)}
                style={{
                  width: '100%',
                  padding: '8px 14px',
                  textAlign: 'left',
                  background: selectedUnified === f.name ? 'var(--bg3)' : 'transparent',
                  borderBottom: '1px solid var(--border)',
                  borderLeft: `3px solid ${selectedUnified === f.name ? 'var(--accent)' : 'transparent'}`,
                  borderRadius: 0,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 2,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                  <span style={{ fontSize: 13, color: 'var(--text)', fontWeight: 500, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {f.name}
                  </span>
                  {f.suffix === '.md' && (
                    <a
                      href={pipeApi.downloadUrl(f.name)}
                      download={f.name}
                      onClick={e => e.stopPropagation()}
                      style={{ fontSize: 11, color: 'var(--accent)', flexShrink: 0 }}
                      title="Download"
                    >
                      ↓
                    </a>
                  )}
                </div>
                <div style={{ fontSize: 11, color: 'var(--text-faint)' }}>
                  {formatSize(f.size)} · {formatDate(f.modified)}
                </div>
              </button>
            ))}
          </div>
        </div>

        {/* ── Right: Preview ─────────────────────────────────────────── */}
        <div style={{ ...colStyle, flex: 2 }}>
          <div style={{ ...colHeader, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span>PREVIEW</span>
            {selectedUnified && (
              <span style={{ fontWeight: 400, color: 'var(--text-faint)', fontSize: 11 }}>
                {selectedUnified}
              </span>
            )}
          </div>
          <div style={{ ...colBody, padding: 0 }}>
            {!selectedUnified && (
              <div style={{ padding: '24px 14px', color: 'var(--text-faint)', fontSize: 13, textAlign: 'center' }}>
                Select a file to preview
              </div>
            )}
            {selectedUnified && !selectedUnified.endsWith('.md') && (
              <div style={{ padding: '24px 14px', color: 'var(--text-faint)', fontSize: 13, textAlign: 'center' }}>
                Preview available for .md files only
              </div>
            )}
            {previewLoading && (
              <div style={{ padding: '24px 14px', color: 'var(--text-faint)', fontSize: 13, textAlign: 'center' }}>
                Loading…
              </div>
            )}
            {preview && !previewLoading && (
              <div style={{ overflow: 'auto', height: '100%' }}>
                <div style={{ padding: '8px 14px', fontSize: 11, color: 'var(--text-faint)', borderBottom: '1px solid var(--border)', flexShrink: 0 }}>
                  {preview.total_rows} rows (showing up to 200)
                </div>
                <div style={{ overflowX: 'auto' }}>
                  <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
                    <thead>
                      <tr>
                        {preview.headers.map((h, i) => (
                          <th key={i} style={{
                            padding: '6px 10px', textAlign: 'left',
                            borderBottom: '1px solid var(--border)',
                            color: 'var(--text-faint)', fontWeight: 600,
                            background: 'var(--bg2)', position: 'sticky', top: 0,
                            whiteSpace: 'nowrap',
                          }}>
                            {h}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {preview.rows.map((row, ri) => (
                        <tr key={ri} style={{ borderBottom: '1px solid var(--border)' }}>
                          {row.map((cell, ci) => (
                            <td key={ci} style={{
                              padding: '5px 10px', color: 'var(--text)',
                              maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
                            }}>
                              {cell}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </div>

      </div>
    </div>
  )
}
