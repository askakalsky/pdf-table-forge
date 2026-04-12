"""
Validator backend — FastAPI server.
Serves cluster data, persists user decisions, and orchestrates pipeline stages.
"""
from __future__ import annotations

import asyncio
import json
import queue
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import os

from dotenv import load_dotenv
from clustering import Cluster, load_clusters
import runner as pr

# ── env ───────────────────────────────────────────────────────────────────────
load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

# ── paths ─────────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent.parent   # pdf-table-forge root
INPUT_DIR = BASE_DIR / "input"
UNIFIED_DIR = BASE_DIR / "output" / "_unified"
PROGRESS_FILE = UNIFIED_DIR / "validator_progress.json"
OUTPUT_MAP = UNIFIED_DIR / "name_map.json"

# ── state (in-memory, persisted to JSON) ──────────────────────────────────────
_clusters: list[Cluster] = []
_cluster_by_id: dict[int, Cluster] = {}


def _rebuild_index() -> None:
    global _cluster_by_id
    _cluster_by_id = {c.id: c for c in _clusters}


def _load_state() -> None:
    global _clusters
    sim_thr = int(os.getenv("SIMILARITY_THRESHOLD", 82))
    auto_thr = int(os.getenv("AUTO_CONFIRM_THRESHOLD", 96))
    _clusters = load_clusters(UNIFIED_DIR, similarity_threshold=sim_thr, auto_confirm_threshold=auto_thr)

    # restore saved progress
    if PROGRESS_FILE.exists():
        saved = json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
        by_id = {c.id: c for c in _clusters}
        for entry in saved.get("clusters", []):
            cid = entry["id"]
            if cid in by_id:
                by_id[cid].canonical = entry["canonical"]
                by_id[cid].confirmed = entry["confirmed"]
                by_id[cid].names = entry["names"]

    _rebuild_index()


def _save_state() -> None:
    data = {
        "clusters": [
            {"id": c.id, "canonical": c.canonical,
             "confirmed": c.confirmed, "names": c.names}
            for c in _clusters
        ]
    }
    tmp = PROGRESS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(PROGRESS_FILE)


# ── app ───────────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"[startup] UNIFIED_DIR={UNIFIED_DIR} exists={UNIFIED_DIR.exists()}")
    _load_state()
    print(f"[startup] loaded {len(_clusters)} clusters")
    yield


app = FastAPI(title="Name Validator", version="1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── schemas ───────────────────────────────────────────────────────────────────
class ConfirmPayload(BaseModel):
    canonical: str
    names: list[str]          # subset of names user kept in this cluster


class MergePayload(BaseModel):
    source_id: int
    target_id: int


class SplitPayload(BaseModel):
    name: str                  # name to move out of cluster into its own


class BulkSkipPayload(BaseModel):
    ids: list[int]


class RestorePayload(BaseModel):
    canonical: str
    names: list[str]
    confirmed: bool


# ── routes ────────────────────────────────────────────────────────────────────

@app.get("/api/clusters")
def get_clusters(confirmed: Optional[bool] = None):
    result = _clusters
    if confirmed is not None:
        result = [c for c in result if c.confirmed == confirmed]
    return [c.to_dict() for c in result]


@app.get("/api/clusters/{cid}")
def get_cluster(cid: int):
    c = _find(cid)
    return c.to_dict()


@app.post("/api/clusters/{cid}/confirm")
def confirm_cluster(cid: int, payload: ConfirmPayload):
    c = _find(cid)
    excluded = [n for n in c.names if n not in payload.names]

    c.canonical = payload.canonical.strip()
    c.names = payload.names if payload.names else c.names
    c.confirmed = True

    # each excluded name becomes its own new pending cluster
    new_clusters = []
    next_id = max(x.id for x in _clusters) + 1
    for name in excluded:
        nc = Cluster(next_id, [name])
        nc.occurrences = list(c.occurrences)
        _clusters.append(nc)
        new_clusters.append(nc.to_dict())
        next_id += 1

    _rebuild_index()
    _save_state()
    return {"cluster": c.to_dict(), "new_clusters": new_clusters}


@app.post("/api/clusters/{cid}/skip")
def skip_cluster(cid: int):
    """Mark as confirmed without changing anything (accept auto-canonical)."""
    c = _find(cid)
    c.confirmed = True
    _save_state()
    return c.to_dict()


@app.post("/api/clusters/merge")
def merge_clusters(payload: MergePayload):
    src = _find(payload.source_id)
    tgt = _find(payload.target_id)
    # move all names from src into tgt
    for name in src.names:
        if name not in tgt.names:
            tgt.names.append(name)
    for occ in src.occurrences:
        tgt.occurrences.append(occ)
    _clusters.remove(src)
    tgt.confirmed = False   # needs re-confirmation after merge
    _rebuild_index()
    _save_state()
    return tgt.to_dict()


@app.post("/api/clusters/{cid}/split")
def split_cluster(cid: int, payload: SplitPayload):
    c = _find(cid)
    name = payload.name
    if name not in c.names:
        raise HTTPException(400, f"Name '{name}' not in cluster {cid}")
    c.names.remove(name)
    c.confirmed = False

    # create new cluster for the split name
    new_id = max(x.id for x in _clusters) + 1
    new_c = Cluster(new_id, [name])
    new_c.occurrences = list(c.occurrences)   # copy, not filter
    c.occurrences = list(c.occurrences)        # detach shared reference
    _clusters.append(new_c)
    _rebuild_index()
    _save_state()
    return {"original": c.to_dict(), "new": new_c.to_dict()}


@app.get("/api/progress")
def get_progress():
    total = len(_clusters)
    confirmed = sum(1 for c in _clusters if c.confirmed)
    auto = sum(1 for c in _clusters if c.auto_confirmed)
    return {
        "total": total,
        "confirmed": confirmed,
        "auto_confirmed": auto,
        "pending": total - confirmed,
        "pct": round(confirmed / total * 100, 1) if total else 0,
    }


@app.post("/api/export")
def export_name_map():
    """Write name_map.json: {raw_name: canonical_name}"""
    name_map: dict[str, str] = {}
    for c in _clusters:
        for name in c.names:
            name_map[name] = c.canonical
    OUTPUT_MAP.write_text(json.dumps(name_map, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"path": str(OUTPUT_MAP), "entries": len(name_map)}


@app.post("/api/clusters/bulk-skip")
def bulk_skip(payload: BulkSkipPayload):
    """Confirm multiple clusters at once (accept auto-canonical for each)."""
    updated = []
    for cid in payload.ids:
        try:
            c = _find(cid)
            c.confirmed = True
            updated.append(c.to_dict())
        except HTTPException:
            pass  # skip missing ids silently
    _save_state()
    return {"updated": updated}


@app.post("/api/clusters/{cid}/restore")
def restore_cluster(cid: int, payload: RestorePayload):
    """Restore a cluster to a previous state (used by undo)."""
    c = _find(cid)
    c.canonical = payload.canonical
    c.names = payload.names
    c.confirmed = payload.confirmed
    _save_state()
    return c.to_dict()


@app.delete("/api/clusters/{cid}")
def delete_cluster(cid: int):
    """Delete a cluster entirely (used by undo for split)."""
    c = _find(cid)
    _clusters.remove(c)
    _rebuild_index()
    _save_state()
    return {"deleted": cid}


@app.get("/api/health")
def health():
    return {"ok": True, "clusters": len(_clusters)}


@app.post("/api/reload")
def reload_clusters():
    _load_state()
    return {"status": "ok", "clusters": len(_clusters)}


# ── pipeline schemas ──────────────────────────────────────────────────────────

class Stage1Payload(BaseModel):
    skip_download: bool = False
    doc: Optional[str] = None


class Stage2Payload(BaseModel):
    review_pass: bool = False
    skip_validation: bool = False
    out: Optional[str] = None


class Stage4Payload(BaseModel):
    pass  # no options currently


# ── pipeline routes ───────────────────────────────────────────────────────────

@app.get("/api/pipeline/status")
def pipeline_status():
    return {
        "stage1": pr.get_stage1_status(),
        "stage2": pr.get_stage2_status(),
        "stage3": pr.get_stage3_status(_clusters),
        "stage4": pr.get_stage4_status(),
    }


@app.get("/api/pipeline/files")
def pipeline_files():
    return pr.get_doc_files()


@app.post("/api/pipeline/stage1/run")
def run_stage1(payload: Stage1Payload):
    cmd = [sys.executable, str(BASE_DIR / "pipeline.py")]
    if payload.skip_download:
        cmd += ["--skip-download"]
    if payload.doc:
        cmd += ["--doc", payload.doc]
    try:
        pr.run_stage("stage1", cmd, BASE_DIR)
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    return {"status": "started"}


@app.post("/api/pipeline/stage1/stop")
def stop_stage1():
    pr.stop_stage("stage1")
    return {"status": "stopped"}


@app.post("/api/pipeline/stage2/run")
def run_stage2(payload: Stage2Payload):
    cmd = [sys.executable, str(BASE_DIR / "unify.py")]
    if payload.review_pass:
        cmd += ["--review-pass"]
    if payload.skip_validation:
        cmd += ["--skip-validation"]
    if payload.out:
        cmd += ["--out", payload.out]
    try:
        pr.run_stage("stage2", cmd, BASE_DIR)
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    return {"status": "started"}


@app.post("/api/pipeline/stage2/stop")
def stop_stage2():
    pr.stop_stage("stage2")
    return {"status": "stopped"}


@app.post("/api/pipeline/stage4/run")
def run_stage4(_payload: Stage4Payload):
    if not OUTPUT_MAP.exists():
        raise HTTPException(400, "name_map.json not found — export it first (Stage 3)")
    md_files = [
        str(f) for f in UNIFIED_DIR.glob("*.md")
        if not f.stem.endswith("_normalized") and "review" not in f.stem
    ]
    if not md_files:
        raise HTTPException(400, "No source .md files found in output/_unified/")
    cmd = [sys.executable, str(BASE_DIR / "normalize.py"), "--apply"] + md_files
    try:
        pr.run_stage("stage4", cmd, BASE_DIR)
    except RuntimeError as e:
        raise HTTPException(409, str(e))
    return {"status": "started"}


@app.post("/api/pipeline/stage4/stop")
def stop_stage4():
    pr.stop_stage("stage4")
    return {"status": "stopped"}


@app.get("/api/pipeline/logs")
async def pipeline_logs():
    """SSE stream: each event is {"stage", "line", "done"?}."""
    async def event_stream():
        while True:
            try:
                item = pr._log_queue.get_nowait()
                yield f"data: {json.dumps(item)}\n\n"
                if item.get("done"):
                    break
            except queue.Empty:
                await asyncio.sleep(0.1)
                yield ": keepalive\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/pipeline/files/preview")
def preview_file(file: str = Query(...)):
    """Return first 200 rows of a .md table file as JSON."""
    path = UNIFIED_DIR / file
    if not path.exists() or path.suffix != ".md":
        raise HTTPException(404, f"File not found: {file}")
    # parse markdown table
    headers: list[str] = []
    rows: list[list[str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not headers:
            headers = cells
            continue
        if all(set(c) <= set("-: ") for c in cells):
            continue
        rows.append(cells)
        if len(rows) >= 200:
            break
    return {"headers": headers, "rows": rows, "total_rows": len(rows)}


@app.get("/api/pipeline/files/download")
def download_file(file: str = Query(...)):
    path = UNIFIED_DIR / file
    if not path.exists():
        raise HTTPException(404, f"File not found: {file}")
    return FileResponse(str(path), filename=file, media_type="text/markdown")


# ── file management routes ────────────────────────────────────────────────────

@app.get("/api/files/list")
def list_unified_files():
    """List all files in output/_unified/ with metadata."""
    if not UNIFIED_DIR.exists():
        return []
    files = []
    for f in sorted(UNIFIED_DIR.iterdir()):
        if f.is_file():
            stat = f.stat()
            files.append({
                "name": f.name,
                "size": stat.st_size,
                "modified": stat.st_mtime,
                "suffix": f.suffix,
            })
    return files


@app.post("/api/files/upload")
async def upload_pdf(file: UploadFile, doc_name: str = Form(...)):
    """Upload a PDF into input/{doc_name}/."""
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are supported")
    safe_name = Path(file.filename).name   # strip any path traversal
    dest = INPUT_DIR / doc_name / safe_name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(await file.read())
    return {"path": str(dest), "doc_name": doc_name}


@app.delete("/api/files/input/{doc_name}")
def delete_doc(doc_name: str):
    """Delete an input document folder (PDF + all derivatives)."""
    import shutil
    # sanitize
    if ".." in doc_name or "/" in doc_name or "\\" in doc_name:
        raise HTTPException(400, "Invalid document name")
    path = INPUT_DIR / doc_name
    if not path.exists():
        raise HTTPException(404, f"Document '{doc_name}' not found in input/")
    shutil.rmtree(path)
    return {"deleted": doc_name}


# ── settings routes ───────────────────────────────────────────────────────────

@app.get("/api/settings")
def get_settings():
    """Read current settings from .env file."""
    from dotenv import dotenv_values
    env = dotenv_values(str(BASE_DIR / ".env"))
    key_list = [k.strip() for k in env.get("GEMINI_API_KEY", "").split(",") if k.strip()]
    return {
        "similarity_threshold": int(env.get("SIMILARITY_THRESHOLD", 82)),
        "auto_confirm_threshold": int(env.get("AUTO_CONFIRM_THRESHOLD", 96)),
        "gemini_key_count": len(key_list),
        "gdrive_url": env.get("GDRIVE_FOLDER_URL", ""),
    }


class ThresholdPayload(BaseModel):
    similarity: int
    auto_confirm: int


@app.post("/api/settings/thresholds")
def update_thresholds(payload: ThresholdPayload):
    """Update clustering thresholds in .env and reload clusters."""
    import re
    if not (50 <= payload.similarity <= 99):
        raise HTTPException(400, "similarity must be 50–99")
    if not (payload.similarity <= payload.auto_confirm <= 100):
        raise HTTPException(400, "auto_confirm must be >= similarity and <= 100")
    env_path = BASE_DIR / ".env"
    text = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
    for key, val in [("SIMILARITY_THRESHOLD", payload.similarity),
                     ("AUTO_CONFIRM_THRESHOLD", payload.auto_confirm)]:
        if re.search(rf"^{key}=", text, re.MULTILINE):
            text = re.sub(rf"^{key}=.*$", f"{key}={val}", text, flags=re.MULTILINE)
        else:
            text += f"\n{key}={val}"
    env_path.write_text(text, encoding="utf-8")
    # reload env so _load_state picks up new values
    load_dotenv(env_path, override=True)
    _load_state()
    return {"ok": True, "clusters_reloaded": len(_clusters)}


# ── util ──────────────────────────────────────────────────────────────────────

def _find(cid: int) -> Cluster:
    c = _cluster_by_id.get(cid)
    if c is None:
        raise HTTPException(404, f"Cluster {cid} not found")
    return c


# ── serve frontend (prod) ─────────────────────────────────────────────────────
_dist = Path(__file__).parent.parent / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=str(_dist), html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8766, reload=False)
