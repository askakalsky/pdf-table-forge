"""
tables_to_md.py

For every image in output/{doc}/auto/tables/ that doesn't yet have a
corresponding .md file, sends it to the Gemini API and saves the
resulting Markdown table alongside the image.

API keys are read from .env as GEMINI_API_KEY_1, GEMINI_API_KEY_2, …
On quota (429) or any API error the script rotates to the next key.
"""

import base64
import os
import sys
import time
from pathlib import Path

import google.generativeai as genai
from google.api_core.exceptions import ResourceExhausted, GoogleAPIError
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

OUTPUT_DIR = Path(__file__).parent / "output"

MODEL_NAME = "gemini-2.0-flash"

PROMPT = (
    "This image contains a table. "
    "Convert it to a well-formatted Markdown table. "
    "Output ONLY the Markdown table — no explanations, no code fences."
)

# Seconds to wait before trying the next key after exhausting the current one
ROTATE_DELAY = 2


# ---------------------------------------------------------------------------
# Key pool
# ---------------------------------------------------------------------------

def load_api_keys() -> list[str]:
    load_dotenv()
    raw = os.getenv("GEMINI_API_KEY", "")
    return [k.strip() for k in raw.split(",") if k.strip()]


class KeyPool:
    def __init__(self, keys: list[str]) -> None:
        if not keys:
            raise ValueError(
                "No Gemini API keys found. "
                "Add GEMINI_API_KEY_1, GEMINI_API_KEY_2, … to .env"
            )
        self._keys = keys
        self._index = 0
        self._exhausted: set[int] = set()

    @property
    def current_key(self) -> str:
        return self._keys[self._index]

    def rotate(self) -> bool:
        """Move to the next available key. Returns False if all are exhausted."""
        self._exhausted.add(self._index)
        for offset in range(1, len(self._keys) + 1):
            next_idx = (self._index + offset) % len(self._keys)
            if next_idx not in self._exhausted:
                self._index = next_idx
                print(f"  [keys] rotated to key #{self._index + 1}")
                return True
        return False

    def reset_exhausted(self) -> None:
        """Call after a successful request to un-mark all keys."""
        self._exhausted.clear()


# ---------------------------------------------------------------------------
# Gemini call
# ---------------------------------------------------------------------------

def image_to_markdown(image_path: Path, pool: KeyPool) -> str:
    """Send image to Gemini and return the Markdown table string."""
    image_bytes = image_path.read_bytes()
    b64 = base64.standard_b64encode(image_bytes).decode()

    while True:
        genai.configure(api_key=pool.current_key)
        model = genai.GenerativeModel(MODEL_NAME)
        try:
            response = model.generate_content([
                {"mime_type": "image/jpeg", "data": b64},
                PROMPT,
            ])
            pool.reset_exhausted()
            return response.text.strip()

        except ResourceExhausted as exc:
            print(f"  [quota] key #{pool._index + 1} exhausted: {exc}")
            time.sleep(ROTATE_DELAY)
            if not pool.rotate():
                raise RuntimeError("All API keys are quota-exhausted.") from exc

        except GoogleAPIError as exc:
            print(f"  [error] API error on key #{pool._index + 1}: {exc}")
            time.sleep(ROTATE_DELAY)
            if not pool.rotate():
                raise RuntimeError("All API keys failed.") from exc


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def process_doc(doc_dir: Path, pool: KeyPool) -> tuple[int, int]:
    """Returns (processed, skipped) counts."""
    tables_dir = doc_dir / "auto" / "tables"
    if not tables_dir.is_dir():
        return 0, 0

    images = sorted(tables_dir.glob("*.jpg")) + sorted(tables_dir.glob("*.png"))
    processed = skipped = 0

    for img_path in images:
        md_path = img_path.with_suffix(".md")
        if md_path.exists():
            skipped += 1
            continue

        print(f"  {img_path.name} ...", end=" ", flush=True)
        try:
            md_text = image_to_markdown(img_path, pool)
            md_path.write_text(md_text, encoding="utf-8")
            print("ok")
            processed += 1
        except Exception as exc:
            print(f"FAILED: {exc}")

    return processed, skipped


def main() -> None:
    keys = load_api_keys()
    print(f"Loaded {len(keys)} API key(s).\n")
    pool = KeyPool(keys)

    if not OUTPUT_DIR.is_dir():
        print(f"Output directory not found: {OUTPUT_DIR}")
        sys.exit(1)

    total_processed = total_skipped = 0
    for doc_dir in sorted(OUTPUT_DIR.iterdir()):
        if not doc_dir.is_dir():
            continue
        tables_dir = doc_dir / "auto" / "tables"
        if not tables_dir.is_dir():
            continue
        print(f"{doc_dir.name}")
        processed, skipped = process_doc(doc_dir, pool)
        total_processed += processed
        total_skipped += skipped
        if skipped:
            print(f"  ({skipped} already converted, skipped)")

    print(f"\nDone. {total_processed} converted, {total_skipped} skipped.")


if __name__ == "__main__":
    main()
