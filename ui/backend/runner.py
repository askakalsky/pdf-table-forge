"""
runner.py — subprocess manager for pdf-table-forge pipeline stages.

Launches stages 1, 2 and 4 as subprocesses, captures their stdout/stderr
into a thread-safe SimpleQueue, and exposes status detectors that read the
filesystem without importing heavyweight pipeline modules.
"""
from __future__ import annotations

import queue
import subprocess
import threading
import time
from pathlib import Path

# ── paths (mirrors main.py BASE_DIR layout) ───────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent.parent  # pdf-table-forge root
INPUT_DIR = BASE_DIR / "input"
OUTPUT_DIR = BASE_DIR / "output"
UNIFIED_DIR = OUTPUT_DIR / "_unified"

# ── state ─────────────────────────────────────────────────────────────────────
_procs: dict[str, subprocess.Popen[str]] = {}
_log_queue: queue.SimpleQueue[dict] = queue.SimpleQueue()

# ── subprocess management ─────────────────────────────────────────────────────

def run_stage(stage_id: str, cmd: list[str], cwd: Path) -> None:
    """Launch a stage subprocess; raises RuntimeError if already running."""
    if stage_id in _procs and _procs[stage_id].poll() is None:
        raise RuntimeError(f"{stage_id} already running")

    # drain previous run's leftover log entries
    try:
        while True:
            _log_queue.get_nowait()
    except queue.Empty:
        pass

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        cwd=str(cwd),
        bufsize=1,
    )
    _procs[stage_id] = proc
    threading.Thread(
        target=_reader_thread, args=(stage_id, proc), daemon=True
    ).start()


def stop_stage(stage_id: str) -> None:
    proc = _procs.get(stage_id)
    if proc and proc.poll() is None:
        proc.terminate()


def _reader_thread(stage_id: str, proc: subprocess.Popen[str]) -> None:
    assert proc.stdout is not None
    for line in proc.stdout:
        _log_queue.put({"stage": stage_id, "line": line.rstrip(), "ts": int(time.time() * 1000)})
    proc.wait()
    _log_queue.put({
        "stage": stage_id,
        "line": f"[exit {proc.returncode}]",
        "ts": int(time.time() * 1000),
        "done": True,
    })
    _procs.pop(stage_id, None)


# ── status detectors ──────────────────────────────────────────────────────────

def _doc_names() -> list[str]:
    """Union of subdirs in input/ and output/ (excluding _unified)."""
    names: set[str] = set()
    if INPUT_DIR.is_dir():
        names.update(d.name for d in INPUT_DIR.iterdir() if d.is_dir())
    if OUTPUT_DIR.is_dir():
        names.update(
            d.name for d in OUTPUT_DIR.iterdir()
            if d.is_dir() and d.name != "_unified"
        )
    return sorted(names)


def get_stage1_status() -> dict:
    running = "stage1" in _procs and _procs["stage1"].poll() is None
    docs = _doc_names()
    done_count = sum(
        1 for d in docs
        if any((OUTPUT_DIR / d / "auto" / "tables").glob("*_merged.md"))
    )
    if running:
        status = "running"
    elif docs and done_count == len(docs):
        status = "done"
    else:
        status = "idle"
    return {"status": status, "docs_total": len(docs), "docs_done": done_count}


def get_stage2_status() -> dict:
    running = "stage2" in _procs and _procs["stage2"].poll() is None
    md_files = [
        f for f in UNIFIED_DIR.glob("*.md")
        if not f.stem.endswith("_normalized") and "review" not in f.stem
    ] if UNIFIED_DIR.exists() else []
    if running:
        status = "running"
    elif md_files:
        status = "done"
    else:
        status = "idle"
    return {"status": status, "files": len(md_files)}


def get_stage3_status(clusters: list) -> dict:
    """Accepts the _clusters list from main.py."""
    if not clusters:
        return {"status": "idle", "total": 0, "confirmed": 0, "pending": 0}
    total = len(clusters)
    confirmed = sum(1 for c in clusters if c.confirmed)
    pending = total - confirmed
    status = "done" if pending == 0 else "idle"
    return {"status": status, "total": total, "confirmed": confirmed, "pending": pending}


def get_stage4_status() -> dict:
    running = "stage4" in _procs and _procs["stage4"].poll() is None
    normalized = list(UNIFIED_DIR.glob("*_normalized.md")) if UNIFIED_DIR.exists() else []
    name_map_ok = (UNIFIED_DIR / "name_map.json").exists()
    if running:
        status = "running"
    elif normalized:
        status = "done"
    elif name_map_ok:
        status = "idle"   # map ready, awaiting apply
    else:
        status = "idle"
    return {"status": status, "files": len(normalized), "name_map_ready": name_map_ok}


def get_doc_files() -> list[dict]:
    """List documents with their pipeline completion state."""
    docs = _doc_names()
    result = []
    for name in docs:
        in_dir = INPUT_DIR / name
        out_dir = OUTPUT_DIR / name
        tables_dir = out_dir / "auto" / "tables"

        has_pdf = bool(list(in_dir.glob("*.pdf"))) if in_dir.is_dir() else False
        image_count = len(list(tables_dir.glob("*.jpg")) + list(tables_dir.glob("*.png"))) \
            if tables_dir.is_dir() else 0
        is_merged = any(tables_dir.glob("*_merged.md")) if tables_dir.is_dir() else False

        result.append({
            "name": name,
            "has_pdf": has_pdf,
            "image_count": image_count,
            "is_merged": is_merged,
        })
    return result
