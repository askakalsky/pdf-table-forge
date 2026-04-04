# AnyOCR

PDF table extraction pipeline: Google Drive → MinerU OCR → Gemini AI → Markdown.

## What it does

1. **Download** — fetches PDFs from a Google Drive shared folder
2. **OCR** — runs MinerU to extract document structure and table images
3. **Extract** — copies table images into a named folder per document
4. **Convert** — sends each table image to Gemini and gets a Markdown table back
5. **Merge** — merges all per-page fragments into one unified Markdown table

Each step is idempotent. Re-running the pipeline resumes from wherever it stopped.

## Requirements

- Python 3.11+, installed in `mineru_env/`
- [MinerU](https://github.com/opendatalab/MinerU) (set up via `setup_mineru_windows.bat`)
- Google Drive API key
- Gemini API key(s)

## Setup

```bash
# 1. Set up MinerU (first time only)
setup_mineru_windows.bat

# 2. Install pipeline dependencies
mineru_env/Scripts/pip install -r requirements.txt

# 3. Create .env from the example
copy .env.example .env
# then fill in your keys
```

**.env**
```
GEMINI_API_KEY=key1,key2,key3
GOOGLE_DRIVE_API_KEY=AIza...
GDRIVE_FOLDER_URL=https://drive.google.com/drive/folders/...
```

## Usage

```bash
# Full pipeline (download → OCR → extract → convert → merge)
mineru_env/Scripts/python pipeline.py

# Resume from a specific step (OCR already done)
mineru_env/Scripts/python pipeline.py --from extract

# Process a single document
mineru_env/Scripts/python pipeline.py --doc "My Document Name"

# Skip the Google Drive download step
mineru_env/Scripts/python pipeline.py --skip-download

# Run individual steps
mineru_env/Scripts/python -m anyocr.download_gdrive
mineru_env/Scripts/python -m anyocr.extract_tables
mineru_env/Scripts/python -m anyocr.tables_to_md
mineru_env/Scripts/python -m anyocr.merge_tables
```

## Directory structure

```
AnyOCR/
├── anyocr/                  # pipeline package
│   ├── gemini.py            # shared Gemini client (key rotation)
│   ├── download_gdrive.py   # step 1: download from Drive
│   ├── extract_tables.py    # step 3: extract table images
│   ├── tables_to_md.py      # step 4: image → Markdown
│   └── merge_tables.py      # step 5: merge fragments
├── input/
│   └── {doc_name}/          # one subfolder per PDF
├── output/
│   └── {doc_name}/auto/
│       ├── images/          # all MinerU images
│       └── tables/
│           ├── *_page*_table*.jpg
│           ├── *_page*_table*.md
│           └── *_merged.md  ← final output
├── pipeline.py              # entry point
├── requirements.txt
└── .env.example
```

## Smart resume

The pipeline checks the output state for each document and skips completed steps:

| State | Next step |
|---|---|
| `_merged.md` exists | done — skip |
| `*.md` exist, no merged | merge |
| `*.jpg` exist, no `.md` | convert → merge |
| `*_middle.json` exists, no `tables/` | extract → convert → merge |
| PDF in `input/`, no output | OCR → extract → convert → merge |

## Gemini key rotation

Set multiple API keys as a comma-separated list. On quota errors (429) or API failures the pipeline automatically switches to the next key.

```
GEMINI_API_KEY=key1,key2,key3
```

## Logs

Progress is written to both stdout and `pipeline.log` (rotating, max 5 MB × 3 files).
