"""
anyocr/merge_tables.py

Merges per-page Markdown table fragments for each document into one
unified table via Gemini. Saves {doc}_merged.md in auto/tables/.
Skips documents where _merged.md already exists.

Usage:
    python -m anyocr.merge_tables
"""

import logging
import sys
from pathlib import Path

from .gemini import KeyPool, call_gemini, load_api_keys

log = logging.getLogger(__name__)

OUTPUT_DIR = Path(__file__).parent.parent / "output"
MODEL = "gemini-flash-lite-latest"

PROMPT_TEMPLATE = """\
Below are {n} Markdown table fragments. They are all parts of the same large table \
split across pages of a PDF. Column headers may be inconsistently formatted between \
fragments (e.g. one fragment may spell out full plan names while another uses \
abbreviations, or the header may span two rows).

Your task:
1. Analyse all fragments and identify the canonical, unified set of column headers.
2. Merge all data rows into one complete Markdown table — no duplicates.
3. Use checkmark symbol for checked cells and leave empty cells blank.
4. Output ONLY the final Markdown table — no explanations, no code fences.

---
{tables}
"""


def run_for_doc(doc_dir: Path, pool: KeyPool) -> bool:
    """Merge tables for one document. Returns True if merge was performed."""
    tables_dir = doc_dir / "auto" / "tables"
    if not tables_dir.is_dir():
        return False

    md_files = sorted(
        f for f in tables_dir.glob("*.md")
        if not f.stem.endswith("_merged")
    )
    if not md_files:
        return False

    merged_path = tables_dir / f"{doc_dir.name}_merged.md"
    if merged_path.exists():
        log.info("%s: merged.md already exists, skipping", doc_dir.name)
        return False

    fragments = [
        f"### Fragment {i} ({p.name})\n\n{p.read_text(encoding='utf-8').strip()}"
        for i, p in enumerate(md_files, 1)
    ]
    prompt = PROMPT_TEMPLATE.format(
        n=len(md_files),
        tables="\n\n---\n\n".join(fragments),
    )

    log.info("%s: merging %d fragment(s) ...", doc_dir.name, len(md_files))
    result = call_gemini(prompt, pool, model=MODEL)
    merged_path.write_text(result, encoding="utf-8")
    log.info("%s: saved %s", doc_dir.name, merged_path.name)
    return True


def run(output_dir: Path | None = None) -> tuple[int, int]:
    """Returns (merged, skipped)."""
    pool = KeyPool(load_api_keys())
    base = output_dir or OUTPUT_DIR
    merged = skipped = 0
    for doc_dir in sorted(base.iterdir()):
        if not doc_dir.is_dir():
            continue
        if run_for_doc(doc_dir, pool):
            merged += 1
        else:
            skipped += 1
    return merged, skipped


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    merged, skipped = run()
    print(f"Done. {merged} merged, {skipped} skipped.")


if __name__ == "__main__":
    main()
