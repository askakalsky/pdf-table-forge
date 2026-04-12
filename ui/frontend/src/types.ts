export interface Occurrence {
  file: string
  carrier: string
  county: string
  plan: string
  row_index: number
}

export interface Cluster {
  id: number
  names: string[]
  canonical: string
  confirmed: boolean
  auto_confirmed: boolean
  confidence: number
  occurrences: Occurrence[]
}

export interface Progress {
  total: number
  confirmed: number
  auto_confirmed: number
  pending: number
  pct: number
}

// ── pipeline orchestrator ──────────────────────────────────────────────────

export type StageStatus = 'idle' | 'running' | 'done' | 'error'

export interface StageInfo {
  status: StageStatus
  docs_total?: number
  docs_done?: number
  files?: number
  total?: number
  confirmed?: number
  pending?: number
  name_map_ready?: boolean
}

export interface PipelineStatus {
  stage1: StageInfo
  stage2: StageInfo
  stage3: StageInfo
  stage4: StageInfo
}

export interface DocFileStatus {
  name: string
  has_pdf: boolean
  image_count: number
  is_merged: boolean
}

export interface LogLine {
  stage: string
  line: string
  ts?: number    // ms since epoch (added by runner.py)
  done?: boolean
}

export interface TablePreview {
  headers: string[]
  rows: string[][]
  total_rows: number
}
