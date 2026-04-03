import json
import shutil
from pathlib import Path

OUTPUT_DIR = Path(__file__).parent / "output"


def find_tables_in_middle(middle: dict) -> list[tuple[int, str]]:
    """
    Return list of (page_idx, image_filename) for every table span found
    in preproc_blocks. Deduped by (page_idx, image_path).
    """
    seen: set[tuple[int, str]] = set()
    results: list[tuple[int, str]] = []

    for page in middle["pdf_info"]:
        page_idx: int = page["page_idx"]
        for block in page.get("preproc_blocks", []):
            _collect_table_spans(block, page_idx, seen, results)

    return results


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


def extract_tables_for_doc(doc_dir: Path) -> int:
    auto_dir = doc_dir / "auto"
    if not auto_dir.is_dir():
        return 0

    candidates = list(auto_dir.glob("*_middle.json"))
    if not candidates:
        return 0

    with candidates[0].open(encoding="utf-8") as f:
        middle = json.load(f)

    tables = find_tables_in_middle(middle)
    # sort by page so numbering is deterministic
    tables.sort(key=lambda t: t[0])

    if not tables:
        return 0

    tables_dir = auto_dir / "tables"
    tables_dir.mkdir(exist_ok=True)

    doc_name = doc_dir.name
    safe_doc_name = doc_name.replace("/", "_").replace("\\", "_")

    page_counters: dict[int, int] = {}
    copied = 0

    for page_idx, image_filename in tables:
        page_counters[page_idx] = page_counters.get(page_idx, 0) + 1
        table_num = page_counters[page_idx]

        src = auto_dir / "images" / image_filename
        if not src.exists():
            print(f"  WARNING: source not found: {src}")
            continue

        ext = src.suffix
        dest_name = f"{safe_doc_name}_page{page_idx + 1}_table{table_num}{ext}"
        dest = tables_dir / dest_name

        shutil.copy2(src, dest)
        copied += 1

    return copied


def main() -> None:
    if not OUTPUT_DIR.is_dir():
        print(f"Output directory not found: {OUTPUT_DIR}")
        return

    total = 0
    for doc_dir in sorted(OUTPUT_DIR.iterdir()):
        if not doc_dir.is_dir():
            continue
        count = extract_tables_for_doc(doc_dir)
        if count > 0:
            print(f"{doc_dir.name}: {count} table(s) -> auto/tables/")
            total += count

    print(f"\nDone. {total} table image(s) extracted total.")


if __name__ == "__main__":
    main()
