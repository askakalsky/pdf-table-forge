# pdf-table-forge

End-to-end pipeline for extracting and normalizing HMO provider tables from PDFs.

```
PDFs → MinerU OCR → Gemini multimodal → human review → normalized Markdown
```

## Pipeline stages

| # | Script | What it does |
|---|--------|--------------|
| 1 | `pipeline.py` | Download PDFs from Google Drive, run MinerU OCR, extract table images, convert each image to Markdown via Gemini, merge per-page fragments into `*_merged.md` per document |
| 2 | `unify.py` | Send all merged table images to Gemini in one multimodal prompt → single unified `output/_unified/*.md` |
| 3 | `ui/` | Web UI **covering all 4 stages**: fuzzy-cluster provider names, human confirms/merges/splits → `name_map.json` |
| 4 | `normalize.py` | Apply `name_map.json` to unified tables → `*_normalized.md` |

Each stage is independently re-runnable. Stages 1 and 2 detect completed work and skip it.

---

## Recommended: Pipeline Orchestrator UI

The `ui/` subproject is a full pipeline orchestrator — run all 4 stages from one web interface with live logs.

```bat
ui\start.bat
```

Opens `http://localhost:5173`. The sidebar shows live status for each stage. Click a stage to run it, view logs, and manage results.

---

## Manual CLI usage

### Requirements

- Python 3.11+ (use `mineru_env/Scripts/python` — the MinerU venv)
- [MinerU](https://github.com/opendatalab/MinerU) (`setup_mineru.bat`)
- Gemini API key(s)
- Google Drive API credentials (`credentials.json` + `token.json`)

### First-time setup

```bat
:: 1. Set up MinerU venv
setup_mineru.bat

:: 2. Install pipeline deps into the venv
mineru_env\Scripts\pip install -r requirements.txt

:: 3. Configure
copy .env.example .env
```

**.env**
```
GEMINI_API_KEY=key1,key2,key3
GOOGLE_DRIVE_API_KEY=AIza...
GDRIVE_FOLDER_URL=https://drive.google.com/drive/folders/...
```

### Stage 1 — Extract

```bash
# Full run (download → OCR → extract → convert → merge)
mineru_env/Scripts/python pipeline.py

# Skip Google Drive download
mineru_env/Scripts/python pipeline.py --skip-download

# Single document only
mineru_env/Scripts/python pipeline.py --doc "Document Name"

# Resume from a specific step
mineru_env/Scripts/python pipeline.py --from extract
```

### Stage 2 — Unify

```bash
# One-shot Gemini pass over all table images → output/_unified/unified_table_oneshot.md
mineru_env/Scripts/python unify.py

# With second-pass review (catches structural errors)
mineru_env/Scripts/python unify.py --review-pass

# Custom output filename
mineru_env/Scripts/python unify.py --out run2.md
```

### Stage 3 — Review

Recommended via the [Pipeline Orchestrator UI](#recommended-pipeline-orchestrator-ui) — it covers all 4 stages.

Backend-only (no frontend):
```bash
cd ui/backend
pip install -r requirements.txt
python main.py          # API at http://localhost:8766
```

When all clusters are confirmed, click "Экспорт JSON" in the UI or call `POST /api/export` → `output/_unified/name_map.json`.

### Stage 4 — Normalize

```bash
# Apply name_map.json to all unified tables
mineru_env/Scripts/python normalize.py --apply output/_unified/run2.md

# Dry-run: preview changes without writing
mineru_env/Scripts/python normalize.py --dry-run output/_unified/run2.md

# Generate LLM-assisted name map (instead of using the UI)
mineru_env/Scripts/python normalize.py output/_unified/run2.md
```

---

## Directory structure

```
pdf-table-forge/
├── anyocr/                        # core OCR library
│   ├── gemini.py                  # Gemini client with key rotation
│   ├── gdrive.py                  # download from Google Drive
│   ├── extract.py                 # MinerU output → table images
│   ├── convert.py                 # table image → Markdown (per page)
│   └── merge.py                   # merge per-page fragments
│
├── pipeline.py                    # Stage 1 orchestrator
├── unify.py                       # Stage 2: one-shot Gemini unification
├── normalize.py                   # Stage 4: apply name_map.json
│
├── ui/                            # Stage 3 + pipeline orchestrator web app
│   ├── start.bat                  # launch everything
│   ├── backend/
│   │   ├── main.py                # FastAPI server (port 8766)
│   │   ├── clustering.py          # fuzzy union-find clustering
│   │   └── runner.py              # subprocess manager + SSE log stream
│   └── frontend/                  # React + Vite (port 5173)
│       └── src/
│           ├── App.tsx            # layout shell with 4-stage nav
│           ├── components/        # StageNav, Stage1–4 panels, LogViewer, ...
│           └── hooks/             # useApi, usePipelineApi, useLogStream
│
├── input/
│   └── {doc_name}/                # PDFs per document
├── output/
│   ├── {doc_name}/auto/tables/    # OCR output per document
│   │   ├── *_page*_table*.jpg
│   │   ├── *_page*_table*.md
│   │   └── *_merged.md
│   └── _unified/                  # Stage 2–4 outputs
│       ├── *.md                   # unified tables
│       ├── *_normalized.md        # final output
│       ├── name_map.json          # raw_name → canonical_name
│       └── validator_progress.json
│
├── mineru_env/                    # MinerU Python venv
├── requirements.txt
├── .env.example
└── setup_mineru.bat
```

---

## Smart resume (Stage 1)

The pipeline checks each document's state and only runs missing steps:

| Filesystem state | Next step |
|---|---|
| `*_merged.md` exists | done — skip |
| `*.md` exist, no merged | merge |
| `*.jpg` exist, no `.md` | convert → merge |
| `*_middle.json` exists, no `tables/` | extract → convert → merge |
| PDF in `input/`, no output | OCR → all steps |

---

## Gemini key rotation

Set multiple API keys as a comma-separated list. On quota errors (429) the client automatically rotates to the next key.

```
GEMINI_API_KEY=key1,key2,key3
```

## Logs

`pipeline.py` writes to stdout and `pipeline.log` (rotating, 5 MB × 3 files).  
The UI streams live logs from any running subprocess via SSE.
