"""
pipeline.py — AnyOCR end-to-end orchestrator

Runs the full pipeline or resumes from the correct step per document.

Steps:
  1. download   — fetch PDFs from Google Drive into input/{doc}/
  2. mineru     — OCR PDFs: mineru -p input/{doc} -b pipeline -o output/
  3. extract    — copy table images to output/{doc}/auto/tables/
  4. to_md      — convert table images to Markdown via Gemini
  5. merge      — merge per-page fragments into one unified table

Smart resume: for each document the pipeline detects the current state
from the filesystem and runs only the missing steps. Documents are
processed in alphabetical order.

Usage:
    python pipeline.py                        # full run / resume all docs
    python pipeline.py --from extract         # force-start from step 3
    python pipeline.py --doc "MyDocument"     # single document only
    python pipeline.py --skip-download        # skip Google Drive step
"""

import argparse
import json
import logging
import logging.handlers
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parent
INPUT_DIR = ROOT / "input"
OUTPUT_DIR = ROOT / "output"

# Use mineru from the project venv so it picks up the correct torch version
MINERU_BIN = ROOT / "mineru_env" / "Scripts" / "mineru.exe"
if not MINERU_BIN.exists():
    MINERU_BIN = ROOT / "mineru_env" / "Scripts" / "mineru"  # Linux/Mac fallback

STEPS = ["download", "mineru", "extract", "to_md", "merge"]


# ---------------------------------------------------------------------------
# Logging setup
# ---------------------------------------------------------------------------

def setup_logging() -> None:
    fmt = "%(asctime)s %(levelname)-8s %(name)s — %(message)s"
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    handlers.append(
        logging.handlers.RotatingFileHandler(
            ROOT / "pipeline.log",
            maxBytes=5 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
    )
    logging.basicConfig(level=logging.INFO, format=fmt, handlers=handlers)


log = logging.getLogger("pipeline")


# ---------------------------------------------------------------------------
# Per-document state detection
# ---------------------------------------------------------------------------

class DocState:
    """Detects which pipeline steps have been completed for a document."""

    def __init__(self, doc_name: str) -> None:
        self.name = doc_name
        self.input_dir = INPUT_DIR / doc_name
        self.auto_dir = OUTPUT_DIR / doc_name / "auto"
        self.tables_dir = self.auto_dir / "tables"

    @property
    def has_pdf(self) -> bool:
        return any(self.input_dir.glob("*.pdf")) if self.input_dir.is_dir() else False

    @property
    def has_mineru_output(self) -> bool:
        return bool(list(self.auto_dir.glob("*_middle.json"))) if self.auto_dir.is_dir() else False

    @property
    def has_table_images(self) -> bool:
        if not self.tables_dir.is_dir():
            return False
        return any(
            p for p in self.tables_dir.iterdir()
            if p.suffix.lower() in {".jpg", ".png"}
        )

    @property
    def has_table_md(self) -> bool:
        if not self.tables_dir.is_dir():
            return False
        return any(
            p for p in self.tables_dir.glob("*.md")
            if not p.stem.endswith("_merged")
        )

    @property
    def is_merged(self) -> bool:
        if not self.tables_dir.is_dir():
            return False
        return any(self.tables_dir.glob("*_merged.md"))

    def first_pending_step(self) -> str | None:
        """Return the name of the first step that still needs to run, or None if done."""
        if self.is_merged:
            return None
        if self.has_table_md:
            return "merge"
        if self.has_table_images:
            return "to_md"
        if self.has_mineru_output:
            return "extract"
        if self.has_pdf:
            return "mineru"
        return "download"


# ---------------------------------------------------------------------------
# Step runners
# ---------------------------------------------------------------------------

def step_download(doc_name: str | None) -> None:
    from anyocr.download_gdrive import run as _run
    import os
    load_dotenv()
    folder_url = os.getenv("GDRIVE_FOLDER_URL", "").strip()
    if not folder_url:
        log.warning("GDRIVE_FOLDER_URL not set — skipping download step")
        return
    dl, skip, fail = _run(folder_url)
    log.info("Download: %d downloaded, %d skipped, %d failed", dl, skip, fail)


def step_mineru(doc_name: str) -> None:
    doc_input = INPUT_DIR / doc_name
    if not doc_input.is_dir():
        log.error("Input dir not found: %s", doc_input)
        raise FileNotFoundError(doc_input)
    log.info("Running MinerU on %s ...", doc_name)
    subprocess.run(
        [str(MINERU_BIN), "-p", str(doc_input), "-b", "pipeline", "-o", str(OUTPUT_DIR)],
        check=True,
    )


def step_extract(doc_name: str) -> None:
    from anyocr.extract_tables import run_for_doc
    doc_dir = OUTPUT_DIR / doc_name
    n = run_for_doc(doc_dir)
    log.info("Extract: %d table image(s) for %s", n, doc_name)


def step_to_md(doc_name: str, pool) -> None:
    from anyocr.tables_to_md import run_for_doc
    doc_dir = OUTPUT_DIR / doc_name
    proc, skip = run_for_doc(doc_dir, pool)
    log.info("to_md: %d converted, %d skipped for %s", proc, skip, doc_name)


def step_merge(doc_name: str, pool) -> None:
    from anyocr.merge_tables import run_for_doc
    doc_dir = OUTPUT_DIR / doc_name
    run_for_doc(doc_dir, pool)


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

def get_doc_names(only: str | None = None) -> list[str]:
    """Return sorted list of document names from input/ and output/."""
    names: set[str] = set()
    if INPUT_DIR.is_dir():
        names.update(d.name for d in INPUT_DIR.iterdir() if d.is_dir())
    if OUTPUT_DIR.is_dir():
        names.update(d.name for d in OUTPUT_DIR.iterdir() if d.is_dir())
    if only:
        return [only] if only in names else []
    return sorted(names)


def run_pipeline(
    force_from: str | None = None,
    only_doc: str | None = None,
    skip_download: bool = False,
) -> None:
    load_dotenv()

    # Lazy-init Gemini pool (only if we'll need it)
    _pool_cache: list = []

    def get_pool():
        if not _pool_cache:
            from anyocr.gemini import KeyPool, load_api_keys
            _pool_cache.append(KeyPool(load_api_keys()))
        return _pool_cache[0]

    # --- Download step (once, not per-document) ---
    if not skip_download and (force_from is None or force_from == "download"):
        step_download(only_doc)

    doc_names = get_doc_names(only_doc)
    if not doc_names:
        log.warning("No documents found in input/ or output/")
        return

    log.info("Processing %d document(s) in alphabetical order", len(doc_names))

    for doc_name in doc_names:
        state = DocState(doc_name)
        start_step = force_from or state.first_pending_step()

        if start_step is None:
            log.info("[%s] already complete, skipping", doc_name)
            continue

        if start_step not in STEPS:
            log.warning("[%s] unknown step %r, skipping", doc_name, start_step)
            continue

        pending = STEPS[STEPS.index(start_step):]
        log.info("[%s] starting from step: %s", doc_name, start_step)

        for step in pending:
            if step == "download":
                continue  # handled globally above
            try:
                if step == "mineru":
                    step_mineru(doc_name)
                elif step == "extract":
                    step_extract(doc_name)
                elif step == "to_md":
                    step_to_md(doc_name, get_pool())
                elif step == "merge":
                    step_merge(doc_name, get_pool())
            except Exception:
                log.exception("[%s] step %r failed — stopping this document", doc_name, step)
                break

    log.info("Pipeline finished.")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main() -> None:
    setup_logging()

    parser = argparse.ArgumentParser(
        description="AnyOCR pipeline: Google Drive -> MinerU -> tables -> Markdown"
    )
    parser.add_argument(
        "--from",
        dest="from_step",
        choices=STEPS,
        help="Force all documents to start from this step",
    )
    parser.add_argument(
        "--doc",
        dest="doc",
        help="Process only this document (by name)",
    )
    parser.add_argument(
        "--skip-download",
        action="store_true",
        help="Skip the Google Drive download step",
    )
    args = parser.parse_args()

    run_pipeline(
        force_from=args.from_step,
        only_doc=args.doc,
        skip_download=args.skip_download,
    )


if __name__ == "__main__":
    main()
