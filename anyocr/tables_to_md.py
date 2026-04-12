"""
anyocr/tables_to_md.py

Converts table images in output/{doc}/auto/tables/ to Markdown via Gemini.
Saves {image}.md alongside each image. Skips already-converted files.

Usage:
    python -m anyocr.tables_to_md
"""

import base64
import logging
import sys
from pathlib import Path

from .gemini import KeyPool, call_gemini, load_api_keys

log = logging.getLogger(__name__)

OUTPUT_DIR = Path(__file__).parent.parent / "output"
MODEL = "gemini-flash-lite-latest"
PROMPT = (
    "This image contains a table. Convert it to a well-formatted Markdown table.\n"
    "Important rules:\n"
    "- Any checkmark, tick, dot, bullet, arrow, or similar symbol (✓ ✔ • · < > ● ◉ ▪) "
    "in a cell means the cell is checked — replace it with ✓\n"
    "- Empty cells stay empty\n"
    "- Output ONLY the Markdown table — no explanations, no code fences."
)


def _image_to_md(image_path: Path, pool: KeyPool) -> str:
    b64 = base64.standard_b64encode(image_path.read_bytes()).decode()
    return call_gemini(PROMPT, pool, model=MODEL, image_b64=b64)


def run_for_doc(doc_dir: Path, pool: KeyPool) -> tuple[int, int]:
    """Returns (processed, skipped)."""
    tables_dir = doc_dir / "auto" / "tables"
    if not tables_dir.is_dir():
        return 0, 0

    images = sorted(
        p for p in tables_dir.iterdir()
        if p.suffix.lower() in {".jpg", ".png"} and not p.stem.endswith("_merged")
    )

    processed = skipped = 0
    for img in images:
        md_path = img.with_suffix(".md")
        if md_path.exists():
            skipped += 1
            continue
        log.info("Converting %s ...", img.name)
        try:
            text = _image_to_md(img, pool)
            md_path.write_text(text, encoding="utf-8")
            processed += 1
        except Exception as exc:
            log.error("Failed %s: %s", img.name, exc)

    return processed, skipped


def run(output_dir: Path | None = None) -> None:
    pool = KeyPool(load_api_keys())
    base = output_dir or OUTPUT_DIR
    for doc_dir in sorted(base.iterdir()):
        if not doc_dir.is_dir():
            continue
        tables_dir = doc_dir / "auto" / "tables"
        if not tables_dir.is_dir():
            continue
        proc, skip = run_for_doc(doc_dir, pool)
        if proc or skip:
            log.info("%s: %d converted, %d skipped", doc_dir.name, proc, skip)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    run()


if __name__ == "__main__":
    main()
