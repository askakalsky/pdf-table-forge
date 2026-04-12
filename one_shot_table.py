"""
one_shot_table.py

Sends ALL table images from all documents in a single multimodal request to Gemini,
producing one unified table in long format.

Images are grouped by source document. The model identifies carrier, county,
column headers and deduplicates rows across documents autonomously.

Three quality layers:
  Layer 1 — improved prompt (carrier list, anti-patterns, self-check)
  Layer 2 — Python post-processor (validate, fix, sort, coverage report)
  Layer 3 — optional second-pass Gemini request (--review-pass)

Output:
  output/_unified/unified_table_oneshot.md   — final table
  output/_unified/review.md                  — rows needing manual review (if any)

Usage:
    python one_shot_table.py
    python one_shot_table.py --review-pass        # enable Layer 3
    python one_shot_table.py --skip-validation    # skip Layer 2
    python one_shot_table.py --out my_table.md
    python one_shot_table.py --dry-run            # no API call
"""

import argparse
import base64
import logging
import re
import sys
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

import google.generativeai as genai
from dotenv import load_dotenv

from anyocr.gemini import KeyPool, call_gemini, load_api_keys

log = logging.getLogger(__name__)

ROOT = Path(__file__).parent
OUTPUT_DIR = ROOT / "output"
MODEL = "gemini-flash-latest"

# ---------------------------------------------------------------------------
# Known carriers — used in prompt and validation
# ---------------------------------------------------------------------------

KNOWN_CARRIERS = [
    "Aetna",
    "Anthem Blue Cross",
    "Blue Shield",
    "Cigna",
    "Health Net",
    "Sharp",
    "UHC",
]

PLAN_KEYWORDS = {
    "hmo", "ppo", "select", "full", "value", "care", "whole",
    "smart", "harmony", "signature", "alliance", "vivity", "trio",
    "basic", "deductible", "network", "access", "salud", "priority",
}

# ---------------------------------------------------------------------------
# Prompts — Layer 1
# ---------------------------------------------------------------------------

PROMPT_PREFIX = """\
You are processing table images extracted from {n_docs} insurance carrier HMO \
network comparison documents for California small group health plans.

The images are grouped by source document. Each group is preceded by a separator \
line showing the document name. Images within a group are ordered by page number.

## Your task

Produce ONE unified table in long format with exactly these columns:

| Canonical Group Name | County | Carrier | Plan Name | Participating |

## Known carriers (use EXACTLY these names in the Carrier column)
- Aetna
- Anthem Blue Cross
- Blue Shield
- Cigna
- Health Net
- Sharp
- UHC

If you identify a carrier not in this list, use the most official-looking name you see.
The Carrier column must NEVER contain a plan name like "Select HMO" or "Full HMO".

## Column structure — CRITICAL
Every row must have EXACTLY 5 pipe-separated values:
| Canonical Group Name | County | Carrier | Plan Name | Participating |

WRONG (missing Carrier — most common error):
| Access Primary Care Medical Group | San Francisco | Select HMO | ✓ |

RIGHT:
| Access Primary Care Medical Group | San Francisco | Anthem Blue Cross | Select HMO | ✓ |

WRONG (checkmark as Plan Name):
| Some Group | Los Angeles | Aetna | ✓ | ✓ |

RIGHT:
| Some Group | Los Angeles | Aetna | HMO | ✓ |

Before outputting, count the | symbols in each row.
Each data row must have exactly 6 pipe characters (including leading and trailing).

## Continuation pages (IMPORTANT)
Many documents span multiple images. Images after the first often have NO header row —
they are direct continuations of the same table.
- Use the SAME column headers from the first image of that document for ALL its images
- The Carrier is the SAME throughout all images of one document
- Geographic section headers (e.g. "LOS ANGELES COUNTY") reset the County value
  for all rows that follow until the next section header

## Per document rules
- Carrier: identify from the table header, column names, logo text, watermark, \
or footer visible in the images.
- County: extract from geographic section headers like "LOS ANGELES COUNTY" \
or "SAN DIEGO COUNTY" that appear as full-row labels — apply that county to \
all data rows that follow until the next section header. \
If county is not present anywhere in the document, leave the column empty.
- Plan Name: each checkmark column becomes a separate row. \
Use the FULL column header name as the Plan Name \
(e.g. "Cigna Select HMO", not just "Select"; \
"Aetna Value Network℠", not just "Value Network").

## Across documents — deduplication & normalization
- Many documents list the same medical group with slightly different spellings. \
Use the most complete, official-looking version as the Canonical Group Name. \
Examples:
  "Allied Pacific Of Calif Ipa"          → "Allied Pacific of California IPA"
  "Cedars – Sinai Health Associates"     → "Cedars-Sinai Health Associates"
  "Lakeside Med Org Burbank N Hollywood" → "Lakeside Medical Group – Burbank/North Hollywood"
- Do NOT merge groups that are genuinely different entities.
- If the exact same (Canonical Group Name, County, Carrier, Plan Name) \
appears in more than one document → keep only ONE row.

## Checkmarks
- Any symbol in a cell (✓ ✔ X x • · ● ◉ ▪ < >) means participating → use ✓
- Empty cell means not participating → leave the Participating column empty
- Skip rows where ALL plan columns are empty

---
"""

PROMPT_SUFFIX = """\

---

## Final self-check before outputting
1. Pick 5 random rows and count their | characters — each row must have exactly 6
2. Verify column 3 (Carrier) contains only insurance company names, never plan names
3. Verify column 4 (Plan Name) contains plan names, never ✓ or checkmark symbols
4. Fix any violations, then output.

Output ONLY the Markdown table — no explanations, no summaries, no code fences.
"""

CONTINUATION_PROMPT = """\
You previously started generating a unified Markdown table from {n_docs} insurance \
carrier HMO network comparison documents, but were cut off due to output length limits.

The table has these columns:
| Canonical Group Name | County | Carrier | Plan Name | Participating |

The last rows you successfully output were:
{last_rows}

Continue outputting the REMAINING rows of the table — starting from the next group \
after "{last_group}". Apply the same rules as before:
- All rows sorted alphabetically by Canonical Group Name
- Do NOT repeat any rows for groups already in the table above
- Known carriers: {carriers}
- Every row must have exactly 5 pipe-separated values
- Use ✓ for participating, empty for not participating

Output ONLY the remaining Markdown data rows — no header, no separator line, \
no explanations, no code fences. Start directly with the first new | row.
"""

REVIEW_PASS_PROMPT = """\
Below is a generated Markdown table with 5 columns:
| Canonical Group Name | County | Carrier | Plan Name | Participating |

Find and fix ONLY these structural errors:
1. Rows with wrong number of columns (not exactly 5 values between pipes)
2. Rows where column 3 (Carrier) contains a plan name instead of a carrier name
3. Rows where column 4 (Plan Name) contains ✓ instead of a plan name

Known carrier names: {carriers}

Return ONLY the fixed rows in this exact format (one per line):
LINE <row_number>: <corrected_full_row>

Row numbers start at 1 (first data row, after the header).
If no errors found, return exactly: OK

Table:
{table}
"""

# ---------------------------------------------------------------------------
# Layer 1 helpers — collect and build parts
# ---------------------------------------------------------------------------

def collect_documents(output_dir: Path) -> dict[str, list[Path]]:
    """Return {doc_name: [sorted table image paths]}, skip _unified and empty docs."""
    docs: dict[str, list[Path]] = {}
    for doc_dir in sorted(output_dir.iterdir()):
        if not doc_dir.is_dir() or doc_dir.name.startswith("_"):
            continue
        tables_dir = doc_dir / "auto" / "tables"
        if not tables_dir.is_dir():
            continue
        images = sorted(
            p for p in tables_dir.iterdir()
            if p.suffix.lower() in {".jpg", ".png"}
            and not p.stem.endswith("_merged")
        )
        if images:
            docs[doc_dir.name] = images
    return docs


def build_parts(docs: dict[str, list[Path]]) -> list:
    """Build the multimodal parts list for the Gemini request."""
    parts: list = [PROMPT_PREFIX.format(n_docs=len(docs))]
    for doc_name, images in docs.items():
        parts.append(f"\n\n--- DOCUMENT: {doc_name} ---\n\n")
        log.info("  [%d images] %s", len(images), doc_name)
        for img_path in images:
            mime = "image/png" if img_path.suffix.lower() == ".png" else "image/jpeg"
            b64 = base64.standard_b64encode(img_path.read_bytes()).decode()
            parts.append({"mime_type": mime, "data": b64})
            parts.append(f"[{img_path.name}]\n")
    parts.append(PROMPT_SUFFIX)
    return parts

# ---------------------------------------------------------------------------
# Layer 2 — Python post-processor
# ---------------------------------------------------------------------------

def strip_code_fences(text: str) -> str:
    """Remove ```markdown ... ``` or ``` ... ``` wrappers if Gemini added them."""
    text = re.sub(r"^```[a-zA-Z]*\n", "", text.strip())
    text = re.sub(r"\n```$", "", text.strip())
    return text.strip()


def parse_table(text: str) -> tuple[list[str], list[list[str]]]:
    """Parse Markdown table into (header_cols, [data_row_cols, ...])."""
    text = strip_code_fences(text)
    header: list[str] = []
    rows: list[list[str]] = []
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            continue
        cols = [c.strip() for c in line.strip().strip("|").split("|")]
        if not any(cols):
            continue
        # Separator row (e.g. | :--- | :--- |)
        if all(re.match(r":?-+:?$", c) or c == "" for c in cols):
            continue
        if not header:
            header = cols
        else:
            rows.append(cols)
    return header, rows


def looks_like_plan(s: str) -> bool:
    """Return True if string looks like a plan name rather than a carrier name."""
    sl = s.lower()
    return any(kw in sl for kw in PLAN_KEYWORDS)


def try_fix_row(
    row: list[str],
    prev_rows: list[list[str]],
) -> list[str] | None:
    """
    Try to fix a row with wrong column count.
    Returns fixed 5-element row or None if unfixable.
    """
    if len(row) == 4:
        # Most common case: Carrier column missing — col[2] is actually Plan Name
        if looks_like_plan(row[2]):
            # Find Carrier from previous row with same Group Name
            group = row[0]
            for prev in reversed(prev_rows):
                if len(prev) == 5 and prev[0] == group:
                    fixed = [row[0], row[1], prev[2], row[2], row[3]]
                    log.warning(
                        "Auto-fixed missing Carrier for '%s': inserted '%s'",
                        group, prev[2],
                    )
                    return fixed
            # No matching previous row — still try: shift cols right, Carrier unknown
            # Leave as-is, will be flagged
        return None
    if len(row) == 6:
        # Extra column — try dropping an empty one
        non_empty = [i for i, c in enumerate(row) if c]
        if len(non_empty) == 5:
            return [row[i] for i in non_empty]
    return None


def validate_and_fix(
    raw: str,
) -> tuple[str, list[list[str]], list[dict]]:
    """
    Parse, validate, and fix the table.
    Returns (fixed_markdown, clean_rows, issues).
    issues is a list of dicts with keys: type, row, original_line.
    """
    header, rows = parse_table(raw)
    if not header:
        log.error("Could not parse table from Gemini response.")
        return raw, [], []

    clean: list[list[str]] = []
    issues: list[dict] = []
    auto_fixed = 0

    for row in rows:
        # Wrong column count
        if len(row) != 5:
            fixed = try_fix_row(row, clean)
            if fixed:
                clean.append(fixed)
                auto_fixed += 1
            else:
                issues.append({
                    "type": "wrong_column_count",
                    "row": row,
                    "detail": f"Expected 5 columns, got {len(row)}",
                })
            continue

        issue_type = None

        # Carrier looks like a plan name
        if looks_like_plan(row[2]) and row[2] not in KNOWN_CARRIERS:
            issue_type = "carrier_is_plan"

        # Plan Name is a checkmark
        if row[3] in ("✓", "✔", "x", "X"):
            issue_type = "plan_is_checkmark"

        if issue_type:
            issues.append({
                "type": issue_type,
                "row": row,
                "detail": f"col[2]={row[2]!r}  col[3]={row[3]!r}",
            })
        else:
            clean.append(row)

    log.info(
        "Validation: %d rows OK, %d auto-fixed, %d sent to review",
        len(clean), auto_fixed, len(issues),
    )
    return header, clean, issues


def sort_rows(rows: list[list[str]]) -> list[list[str]]:
    """Sort rows by (Group Name, County, Carrier, Plan Name) with unicode normalisation."""
    def key(row: list[str]) -> tuple:
        def norm(s: str) -> str:
            s = unicodedata.normalize("NFKD", s)
            s = s.replace("\u2013", "-").replace("\u2014", "-")  # en-dash, em-dash
            return s.lower().strip()
        return (norm(row[0]), norm(row[1]), norm(row[2]), norm(row[3]))
    return sorted(rows, key=key)


def render_table(header: list[str], rows: list[list[str]]) -> str:
    """Render header + rows back to Markdown table string."""
    sep = [":---"] * len(header)
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(sep) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def save_review(issues: list[dict], path: Path) -> None:
    """Write review.md with rows that need manual attention."""
    by_type: dict[str, list[dict]] = {}
    for issue in issues:
        by_type.setdefault(issue["type"], []).append(issue)

    lines = [
        "# Rows requiring manual review",
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Total issues: {len(issues)}",
        "",
    ]
    for issue_type, items in by_type.items():
        lines.append(f"## {issue_type} ({len(items)} row{'s' if len(items)>1 else ''})")
        for item in items:
            row_str = "| " + " | ".join(item["row"]) + " |"
            lines.append(row_str)
            lines.append(f"_Issue: {item['detail']}_")
            lines.append("")

    path.write_text("\n".join(lines), encoding="utf-8")
    log.warning("Review file written: %s", path)


def log_coverage(rows: list[list[str]]) -> None:
    """Log a coverage report: carriers, counties, plans."""
    carriers = Counter(r[2] for r in rows if len(r) > 2)
    counties = Counter(r[1] for r in rows if len(r) > 1 and r[1])
    plans = Counter(r[3] for r in rows if len(r) > 3)

    log.info("Coverage report:")
    log.info("  Total rows: %d", len(rows))
    log.info("  Carriers (%d): %s", len(carriers),
             ", ".join(f"{k}={v}" for k, v in carriers.most_common()))
    log.info("  Counties (%d): top 5 — %s", len(counties),
             ", ".join(f"{k}={v}" for k, v in counties.most_common(5)))
    log.info("  Plan names (%d): %s", len(plans),
             ", ".join(f"{k}={v}" for k, v in plans.most_common(10)))

# ---------------------------------------------------------------------------
# Layer 3 — optional second-pass Gemini review
# ---------------------------------------------------------------------------

def second_pass_review(
    header: list[str],
    rows: list[list[str]],
    pool: KeyPool,
) -> list[list[str]]:
    """
    Send the table as text to Gemini for structural error correction.
    Returns potentially patched rows list.
    """
    table_text = render_table(header, rows)
    prompt = REVIEW_PASS_PROMPT.format(
        carriers=", ".join(KNOWN_CARRIERS),
        table=table_text,
    )
    log.info("Running second-pass review via Gemini (%d rows) ...", len(rows))
    result = call_gemini(prompt, pool, model=MODEL)

    if result.strip().upper() == "OK":
        log.info("Second-pass: no issues found.")
        return rows

    # Parse patches: "LINE N: | col1 | col2 | ..."
    patched = list(rows)
    for line in result.splitlines():
        m = re.match(r"LINE\s+(\d+):\s*(\|.*)", line.strip())
        if not m:
            continue
        idx = int(m.group(1)) - 1  # 1-based → 0-based
        raw_row = [c.strip() for c in m.group(2).strip().strip("|").split("|")]
        if 0 <= idx < len(patched) and len(raw_row) == 5:
            log.info("Second-pass patched row %d: %s", idx + 1, raw_row)
            patched[idx] = raw_row
        else:
            log.warning("Second-pass: could not apply patch for LINE %d", idx + 1)

    return patched

# ---------------------------------------------------------------------------
# Continuation logic
# ---------------------------------------------------------------------------

MAX_CONTINUATIONS = 5  # safety cap on continuation loops


def is_truncated(response) -> bool:
    """Return True if the response was cut off due to MAX_TOKENS."""
    reason = str(response.candidates[0].finish_reason) if response.candidates else ""
    return reason in ("FinishReason.MAX_TOKENS", "2", "MAX_TOKENS")


def build_continuation_parts(
    docs: dict[str, list[Path]],
    accumulated_rows: list[list[str]],
) -> list:
    """
    Build parts for a continuation request.
    Includes all images + a text prompt explaining what was already output.
    """
    last_group = accumulated_rows[-1][0] if accumulated_rows else ""
    # Show last 10 rows as context so model knows exactly where to resume
    last_rows_text = "\n".join(
        "| " + " | ".join(r) + " |"
        for r in accumulated_rows[-10:]
    )
    continuation_text = CONTINUATION_PROMPT.format(
        n_docs=len(docs),
        last_rows=last_rows_text,
        last_group=last_group,
        carriers=", ".join(KNOWN_CARRIERS),
    )
    # Re-use all image parts, replace the suffix with continuation prompt
    parts: list = [PROMPT_PREFIX.format(n_docs=len(docs))]
    for doc_name, images in docs.items():
        parts.append(f"\n\n--- DOCUMENT: {doc_name} ---\n\n")
        for img_path in images:
            mime = "image/png" if img_path.suffix.lower() == ".png" else "image/jpeg"
            b64 = base64.standard_b64encode(img_path.read_bytes()).decode()
            parts.append({"mime_type": mime, "data": b64})
            parts.append(f"[{img_path.name}]\n")
    parts.append(continuation_text)
    return parts


def generate_with_continuation(
    docs: dict[str, list[Path]],
    model: genai.GenerativeModel,
    gen_config: genai.GenerationConfig,
) -> tuple[str, int]:
    """
    Generate the full table, automatically continuing if truncated.
    Returns (full_raw_text, total_api_calls).
    """
    # Initial request
    parts = build_parts(docs)
    log.info("Sending %d parts to %s ...", len(parts), MODEL)
    response = model.generate_content(parts, generation_config=gen_config)

    calls = 1
    truncated = is_truncated(response)
    log.info("Finish reason: %s%s", response.candidates[0].finish_reason,
             " [TRUNCATED]" if truncated else "")
    raw = response.text.strip()

    if not truncated:
        return raw, calls

    # Parse what we have so far
    header, accumulated, _ = validate_and_fix(raw)
    log.warning("Truncated after %d rows — starting continuation loop", len(accumulated))

    for attempt in range(1, MAX_CONTINUATIONS + 1):
        if not accumulated:
            log.error("No rows accumulated, cannot continue.")
            break

        log.info("Continuation %d/%d — resuming after '%s' ...",
                 attempt, MAX_CONTINUATIONS, accumulated[-1][0])
        cont_parts = build_continuation_parts(docs, accumulated)
        response = model.generate_content(cont_parts, generation_config=gen_config)
        calls += 1

        truncated = is_truncated(response)
        log.info("Continuation %d finish reason: %s%s",
                 attempt, response.candidates[0].finish_reason,
                 " [TRUNCATED]" if truncated else "")

        cont_raw = response.text.strip()
        # Parse continuation rows (no header expected)
        _, new_rows, _ = validate_and_fix(
            "| Canonical Group Name | County | Carrier | Plan Name | Participating |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            + cont_raw
        )

        if not new_rows:
            log.warning("Continuation %d returned no parseable rows — stopping.", attempt)
            break

        log.info("Continuation %d added %d rows", attempt, len(new_rows))
        accumulated.extend(new_rows)

        if not truncated:
            log.info("Continuation complete after %d attempt(s).", attempt)
            break
    else:
        log.warning("Reached max continuations (%d) — table may still be incomplete.", MAX_CONTINUATIONS)

    # Rebuild raw from accumulated rows for downstream processing
    full_raw = render_table(header, accumulated)
    return full_raw, calls


# ---------------------------------------------------------------------------
# Main run function
# ---------------------------------------------------------------------------

def run(
    output_dir: Path | None = None,
    out_filename: str = "unified_table_oneshot.md",
    dry_run: bool = False,
    skip_validation: bool = False,
    review_pass: bool = False,
) -> Path:
    load_dotenv()
    base = output_dir or OUTPUT_DIR

    docs = collect_documents(base)
    if not docs:
        log.error("No table images found in %s", base)
        sys.exit(1)

    total_images = sum(len(imgs) for imgs in docs.values())
    log.info("Documents: %d  |  Total images: %d", len(docs), total_images)
    for doc_name, images in docs.items():
        log.info("  %3d  %s", len(images), doc_name)

    if dry_run:
        log.info("Dry run — skipping API call.")
        return base / "_unified" / out_filename

    # --- Layer 1: Generate (with auto-continuation on truncation) ---
    pool = KeyPool(load_api_keys())
    genai.configure(api_key=pool.current_key)
    gen_model = genai.GenerativeModel(MODEL)
    gen_config = genai.GenerationConfig(
        temperature=0.0,
        candidate_count=1,
        max_output_tokens=65536,
    )
    raw, api_calls = generate_with_continuation(docs, gen_model, gen_config)
    log.info("Generation complete (%d API call(s))", api_calls)

    unified_dir = base / "_unified"
    unified_dir.mkdir(exist_ok=True)

    # --- Layer 2: Validate & fix ---
    if skip_validation:
        log.info("Skipping validation (--skip-validation).")
        out_path = unified_dir / out_filename
        out_path.write_text(raw, encoding="utf-8")
        log.info("Saved → %s", out_path)
        return out_path

    header, clean_rows, issues = validate_and_fix(raw)

    # --- Layer 3: Second-pass (optional) ---
    if review_pass and clean_rows:
        clean_rows = second_pass_review(header, clean_rows, pool)

    # Sort
    clean_rows = sort_rows(clean_rows)

    # Render and save
    final_text = render_table(header, clean_rows)
    out_path = unified_dir / out_filename
    out_path.write_text(final_text, encoding="utf-8")
    log.info("Saved → %s", out_path)

    # Save review file if needed
    if issues:
        save_review(issues, unified_dir / "review.md")
    else:
        review_path = unified_dir / "review.md"
        if review_path.exists():
            review_path.unlink()

    # Coverage
    log_coverage(clean_rows)

    return out_path


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    parser = argparse.ArgumentParser(
        description="One-shot unified HMO table via Gemini multimodal"
    )
    parser.add_argument(
        "--output-dir", type=Path, default=None,
        help="Base output directory (default: output/)",
    )
    parser.add_argument(
        "--out", default="unified_table_oneshot.md",
        help="Output filename inside output/_unified/ (default: unified_table_oneshot.md)",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Print document/image list without making an API call",
    )
    parser.add_argument(
        "--skip-validation", action="store_true",
        help="Skip Python post-processor (Layer 2)",
    )
    parser.add_argument(
        "--review-pass", action="store_true",
        help="Enable second-pass Gemini review for structural errors (Layer 3)",
    )
    args = parser.parse_args()

    out_path = run(
        output_dir=args.output_dir,
        out_filename=args.out,
        dry_run=args.dry_run,
        skip_validation=args.skip_validation,
        review_pass=args.review_pass,
    )
    if not args.dry_run:
        print(f"Done: {out_path}")


if __name__ == "__main__":
    main()
