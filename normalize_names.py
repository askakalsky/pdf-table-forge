"""
normalize_names.py

Collects all unique medical group / IPA names from unified table files,
sends them to Gemini as a text-only request for canonicalization,
and saves:
  output/_unified/name_map.json        — {raw_name: canonical_name}
  output/_unified/name_map_review.md   — human-readable diff table

Usage:
    python normalize_names.py                        # process all *_unified/*.md files
    python normalize_names.py --files run3.md run4.md
    python normalize_names.py --apply run3.md        # apply map and produce cleaned file
    python normalize_names.py --dry-run              # show names, no API call
"""

import argparse
import json
import logging
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

from anyocr.gemini import KeyPool, call_gemini, load_api_keys

log = logging.getLogger(__name__)

ROOT = Path(__file__).parent
OUTPUT_DIR = ROOT / "output"
UNIFIED_DIR = OUTPUT_DIR / "_unified"
MODEL = "gemini-flash-latest"

# ---------------------------------------------------------------------------
# Prompt
# ---------------------------------------------------------------------------

NORMALIZE_PROMPT = """\
Below is a list of medical group / IPA names extracted from multiple insurance \
carrier HMO network comparison documents for California.

Many entries refer to the SAME organization but are spelled differently due to \
OCR variations, abbreviations, punctuation differences, or inconsistent formatting.

Your task: for each name, provide the single best canonical version.

Rules:
1. Use the most complete, official-looking spelling as the canonical name
2. Standardize punctuation: use "–" (en-dash) for location separators, \
   not "—" (em-dash), not "-" (hyphen)
3. Keep official suffixes: "IPA", "Medical Group", "Health Network", etc.
4. Do NOT merge names that are genuinely different entities \
   (e.g. same brand but different location → keep separate)
5. Preserve registered trademark symbols (℠, ®) only if they appear in \
   the majority of variants; otherwise omit them
6. Fix obvious OCR errors (e.g. "Hlth" → "Health", "Org" → "Organization", \
   "Med" → "Medical", "Grp" → "Group", "Phys" → "Physicians")

Return ONLY valid JSON in this exact format:
{{
  "raw_name_1": "Canonical Name 1",
  "raw_name_2": "Canonical Name 2",
  ...
}}

No explanations, no markdown, no code fences — just the JSON object.

Names to canonicalize ({n} total):
{names}
"""

# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

def parse_group_names(path: Path) -> set[str]:
    """Extract all unique group names (column 0) from a unified table file."""
    names: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        if line.startswith("| :"):
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        if not cols or cols[0] in ("Canonical Group Name", ""):
            continue
        if len(cols) >= 1 and cols[0]:
            names.add(cols[0])
    return names


def collect_all_names(unified_dir: Path, filenames: list[str] | None = None) -> set[str]:
    """Collect unique group names from all (or specified) unified table files."""
    if filenames:
        paths = [unified_dir / f for f in filenames]
    else:
        paths = sorted(unified_dir.glob("*.md"))
        paths = [p for p in paths if not p.name.startswith("review") and
                 not p.name.startswith("name_map")]

    all_names: set[str] = set()
    for p in paths:
        if not p.exists():
            log.warning("File not found: %s", p)
            continue
        names = parse_group_names(p)
        log.info("  %4d names from %s", len(names), p.name)
        all_names.update(names)

    log.info("Total unique names: %d", len(all_names))
    return all_names


# ---------------------------------------------------------------------------
# Gemini normalization — chunked to stay within token limits
# ---------------------------------------------------------------------------

CHUNK_SIZE = 200  # names per Gemini request


def normalize_chunk(names: list[str], pool: KeyPool) -> dict[str, str]:
    """Send one chunk of names to Gemini, return {raw: canonical} dict."""
    names_block = "\n".join(f'  "{n}"' for n in names)
    prompt = NORMALIZE_PROMPT.format(n=len(names), names=names_block)

    raw = call_gemini(prompt, pool, model=MODEL)

    # Strip code fences if Gemini added them
    raw = re.sub(r"^```[a-zA-Z]*\n?", "", raw.strip())
    raw = re.sub(r"\n?```$", "", raw.strip())

    try:
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError("Expected JSON object")
        return result
    except (json.JSONDecodeError, ValueError) as e:
        log.error("Failed to parse Gemini JSON response: %s\nRaw: %s", e, raw[:500])
        # Fallback: return identity mapping for this chunk
        return {n: n for n in names}


def normalize_all(names: set[str], pool: KeyPool, chunk_size: int = CHUNK_SIZE) -> dict[str, str]:
    """Normalize all names, chunking if necessary."""
    sorted_names = sorted(names)
    name_map: dict[str, str] = {}

    chunks = [
        sorted_names[i:i + chunk_size]
        for i in range(0, len(sorted_names), chunk_size)
    ]
    log.info("Sending %d names in %d chunk(s) to Gemini ...", len(names), len(chunks))

    for i, chunk in enumerate(chunks, 1):
        log.info("  Chunk %d/%d (%d names) ...", i, len(chunks), len(chunk))
        result = normalize_chunk(chunk, pool)
        name_map.update(result)

        # Fill in any names the model missed
        for n in chunk:
            if n not in name_map:
                name_map[n] = n

    log.info("Normalization complete: %d mappings", len(name_map))
    return name_map


# ---------------------------------------------------------------------------
# Save outputs
# ---------------------------------------------------------------------------

def save_name_map(name_map: dict[str, str], unified_dir: Path) -> Path:
    """Save name_map.json."""
    path = unified_dir / "name_map.json"
    path.write_text(json.dumps(name_map, ensure_ascii=False, indent=2), encoding="utf-8")
    log.info("Saved name_map.json (%d entries)", len(name_map))
    return path


def save_review_md(name_map: dict[str, str], unified_dir: Path) -> Path:
    """Save name_map_review.md — human-readable diff."""
    changed = {k: v for k, v in name_map.items() if k != v}
    unchanged = {k: v for k, v in name_map.items() if k == v}

    lines = [
        "# Name Normalization Review",
        f"Total mappings: {len(name_map)}  |  "
        f"Changed: {len(changed)}  |  Unchanged: {len(unchanged)}",
        "",
        "## Changed names",
        "",
        "| Raw Name | Canonical Name |",
        "| :--- | :--- |",
    ]
    for raw, canon in sorted(changed.items()):
        lines.append(f"| {raw} | **{canon}** |")

    lines += [
        "",
        "## Unchanged names",
        "",
        "| Name |",
        "| :--- |",
    ]
    for name in sorted(unchanged):
        lines.append(f"| {name} |")

    path = unified_dir / "name_map_review.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    log.info(
        "Saved name_map_review.md (%d changed, %d unchanged)",
        len(changed), len(unchanged),
    )
    return path


# ---------------------------------------------------------------------------
# Apply mapping to a table file
# ---------------------------------------------------------------------------

def apply_name_map(source: Path, name_map: dict[str, str], unified_dir: Path) -> Path:
    """
    Apply name_map to a unified table file, replacing Group Names with canonical versions.
    Deduplicates rows that become identical after normalization.
    Saves to {stem}_normalized.md.
    """
    rows: list[tuple] = []
    header: list[str] = []

    for line in source.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        if line.startswith("| :"):
            continue
        cols = [c.strip() for c in line.strip("|").split("|")]
        if cols[0] == "Canonical Group Name":
            header = cols
            continue
        if len(cols) == 5:
            canonical = name_map.get(cols[0], cols[0])
            rows.append((canonical, cols[1], cols[2], cols[3], cols[4]))

    # Deduplicate
    seen: set[tuple] = set()
    deduped: list[tuple] = []
    for row in rows:
        if row not in seen:
            seen.add(row)
            deduped.append(row)

    # Sort
    def sort_key(r: tuple) -> tuple:
        import unicodedata
        def norm(s: str) -> str:
            s = unicodedata.normalize("NFKD", s)
            return s.replace("\u2013", "-").replace("\u2014", "-").lower().strip()
        return (norm(r[0]), norm(r[1]), norm(r[2]), norm(r[3]))

    deduped.sort(key=sort_key)

    lines = [
        "| " + " | ".join(header or ["Canonical Group Name", "County", "Carrier", "Plan Name", "Participating"]) + " |",
        "| " + " | ".join([":---"] * 5) + " |",
    ]
    for row in deduped:
        lines.append("| " + " | ".join(row) + " |")

    out_path = unified_dir / (source.stem + "_normalized.md")
    out_path.write_text("\n".join(lines), encoding="utf-8")
    log.info(
        "Applied map to %s: %d → %d rows (-%d dupes) → %s",
        source.name, len(rows), len(deduped), len(rows) - len(deduped), out_path.name,
    )
    return out_path


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    load_dotenv()

    parser = argparse.ArgumentParser(
        description="Normalize medical group names across unified table files"
    )
    parser.add_argument(
        "--files", nargs="+", default=None,
        help="Specific filenames inside output/_unified/ to process (default: all *.md)",
    )
    parser.add_argument(
        "--apply", nargs="+", default=None,
        help="Apply existing name_map.json to these files and save *_normalized.md",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Collect and show names without calling Gemini",
    )
    parser.add_argument(
        "--chunk-size", type=int, default=CHUNK_SIZE,
        help=f"Names per Gemini request (default: {CHUNK_SIZE})",
    )
    args = parser.parse_args()

    unified_dir = UNIFIED_DIR
    unified_dir.mkdir(exist_ok=True)

    # --apply: just apply existing map
    if args.apply:
        map_path = unified_dir / "name_map.json"
        if not map_path.exists():
            log.error("name_map.json not found. Run without --apply first.")
            sys.exit(1)
        name_map = json.loads(map_path.read_text(encoding="utf-8"))
        log.info("Loaded name_map.json (%d entries)", len(name_map))
        for fname in args.apply:
            src = unified_dir / fname
            if not src.exists():
                log.warning("File not found: %s", src)
                continue
            apply_name_map(src, name_map, unified_dir)
        return

    # Collect names
    all_names = collect_all_names(unified_dir, args.files)
    if not all_names:
        log.error("No names found.")
        sys.exit(1)

    if args.dry_run:
        log.info("Dry run — skipping Gemini call.")
        print(f"Would normalize {len(all_names)} names.")
        for n in sorted(all_names)[:20]:
            print(f"  {n}")
        if len(all_names) > 20:
            print(f"  ... and {len(all_names) - 20} more")
        return

    # Normalize
    chunk_size = args.chunk_size
    pool = KeyPool(load_api_keys())
    name_map = normalize_all(all_names, pool, chunk_size)

    # Save
    save_name_map(name_map, unified_dir)
    save_review_md(name_map, unified_dir)

    # Stats
    changed = sum(1 for k, v in name_map.items() if k != v)
    print(f"Done. {len(name_map)} names, {changed} normalized.")
    print(f"  name_map.json        -> {unified_dir / 'name_map.json'}")
    print(f"  name_map_review.md   -> {unified_dir / 'name_map_review.md'}")
    print()
    print("To apply to a file:")
    print("  python normalize_names.py --apply run3.md run4.md")


if __name__ == "__main__":
    main()
