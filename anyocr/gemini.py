"""
anyocr/gemini.py

Shared Gemini API utilities: key pool with rotation and a unified
generate call (text-only or multimodal with a single image).
"""

import logging
import os
import time

import google.generativeai as genai
from google.api_core.exceptions import GoogleAPIError, ResourceExhausted
from dotenv import load_dotenv

log = logging.getLogger(__name__)

ROTATE_DELAY = 2  # seconds between key rotation attempts


def load_api_keys() -> list[str]:
    load_dotenv()
    raw = os.getenv("GEMINI_API_KEY", "")
    keys = [k.strip() for k in raw.split(",") if k.strip()]
    if not keys:
        raise ValueError(
            "No Gemini API keys found. "
            "Set GEMINI_API_KEY=key1,key2,... in .env"
        )
    return keys


class KeyPool:
    def __init__(self, keys: list[str]) -> None:
        self._keys = keys
        self._index = 0
        self._exhausted: set[int] = set()

    @property
    def current_key(self) -> str:
        return self._keys[self._index]

    def rotate(self) -> bool:
        """Move to the next non-exhausted key. Returns False if all exhausted."""
        self._exhausted.add(self._index)
        for offset in range(1, len(self._keys) + 1):
            nxt = (self._index + offset) % len(self._keys)
            if nxt not in self._exhausted:
                self._index = nxt
                log.info("Rotated to API key #%d", self._index + 1)
                return True
        return False

    def reset_exhausted(self) -> None:
        self._exhausted.clear()


def call_gemini(
    prompt: str,
    pool: KeyPool,
    *,
    model: str,
    image_b64: str | None = None,
    mime: str = "image/jpeg",
) -> str:
    """
    Call Gemini with optional image attachment.
    Rotates keys on quota (429) or API errors.
    """
    while True:
        genai.configure(api_key=pool.current_key)
        gen_model = genai.GenerativeModel(model)
        parts: list = []
        if image_b64:
            parts.append({"mime_type": mime, "data": image_b64})
        parts.append(prompt)

        try:
            response = gen_model.generate_content(parts)
            pool.reset_exhausted()
            return response.text.strip()

        except ResourceExhausted as exc:
            log.warning("Key #%d quota exhausted: %s", pool._index + 1, exc)
            time.sleep(ROTATE_DELAY)
            if not pool.rotate():
                raise RuntimeError("All Gemini API keys are quota-exhausted.") from exc

        except GoogleAPIError as exc:
            log.error("API error on key #%d: %s", pool._index + 1, exc)
            time.sleep(ROTATE_DELAY)
            if not pool.rotate():
                raise RuntimeError("All Gemini API keys failed.") from exc
