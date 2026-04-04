"""
anyocr/extract_tables.py

Reads *_middle.json produced by MinerU and copies table images from
output/{doc}/auto/images/ into output/{doc}/auto/tables/ with
human-readable names: {doc}_page{N}_table{M}.jpg

Usage:
    python -m anyocr.extract_tables
    python -m anyocr.extract_tables <output_dir>
"""

import logging
import shutil
import sys
from pathlib import Path

log = logging.getLogger(__name__)

OUTPUT_DIR = Path(__file__).parent.parent / "output"


def _collect_table_spans(
    obj,
    page_idx: int,
    seen: set,
    results: list,
) -> None:
    if isinstance(obj, dict):
        if obj.get("type") == "table" and obj.get("image_path"):
            key = (page_idx, obj["image_path"])
            if key not in seen:
                seen.add(key)
                results.append(key)
        for v in obj.values():
            _collect_table_spans(v, page_idx, seen, results)
    elif isinstance(obj, list):
        for item in obj:
            _collect_table_spans(item, page_idx, seen, results)


def find_tables_in_middle(middle: dict) -> list[tuple[int, str]]:
    """Return sorted (page_idx, image_filename) pairs from preproc_blocks."""
    import json as _json  # noqa: F401 – only to make the function importable standalone
    seen: set[tuple[int, str]] = set()
    results: list[tuple[int, str]] = []
    for page in middle["pdf_info"]:
        for block in page.get("preproc_blocks", []):
            _collect_table_spans(block, page["page_idx"], seen, results)
    results.sort(key=lambda t: t[0])
    return results


def run_for_doc(doc_dir: Path) -> int:
    """Extract tables for one document. Returns count of copied images."""
    import json

    auto_dir = doc_dir / "auto"
    if not auto_dir.is_dir():
        return 0

    candidates = list(auto_dir.glob("*_middle.json"))
    if not candidates:
        return 0

    with candidates[0].open(encoding="utf-8") as f:
        middle = json.load(f)

    tables = find_tables_in_middle(middle)
    if not tables:
        log.info("%s: no tables found", doc_dir.name)
        return 0

    tables_dir = auto_dir / "tables"
    tables_dir.mkdir(exist_ok=True)

    safe_name = doc_dir.name.replace("/", "_").replace("\\", "_")
    page_counters: dict[int, int] = {}
    copied = 0

    for page_idx, image_filename in tables:
        page_counters[page_idx] = page_counters.get(page_idx, 0) + 1
        table_num = page_counters[page_idx]
        src = auto_dir / "images" / image_filename
        if not src.exists():
            log.warning("Source not found: %s", src)
            continue
        dest = tables_dir / f"{safe_name}_page{page_idx + 1}_table{table_num}{src.suffix}"
        shutil.copy2(src, dest)
        copied += 1

    return copied


def run(output_dir: Path | None = None) -> dict[str, int]:
    base = output_dir or OUTPUT_DIR
    counts: dict[str, int] = {}
    for doc_dir in sorted(base.iterdir()):
        if not doc_dir.is_dir():
            continue
        n = run_for_doc(doc_dir)
        if n > 0:
            log.info("%s: %d table image(s) extracted", doc_dir.name, n)
            counts[doc_dir.name] = n
    return counts


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    output_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    counts = run(output_dir)
    total = sum(counts.values())
    print(f"Done. {total} table image(s) extracted across {len(counts)} document(s).")


if __name__ == "__main__":
    main()
