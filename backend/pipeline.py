"""
Orchestrates the full pipeline (Tasks 1-12) as a background job, writing
progress to data/pipeline_status.json so the frontend can poll it. Wraps the
existing, already-verified src/*.py modules directly -- none of that logic
is duplicated or rewritten here.
"""
from __future__ import annotations

import json
import threading
import traceback
from dataclasses import asdict
from pathlib import Path

from src import embed_chunks, setup_vector_index
from src.aws_config import load_env
from src.ingestion import record_metadata, scrape_documents, upload_documents
from src.processing import chunk_documents, dedupe_documents, expand_zips, extract_text, transcribe_audio
from src.test_mode import filter_for_test_mode, is_test_mode

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATUS_PATH = PROJECT_ROOT / "data" / "pipeline_status.json"
MANIFEST_PATH = PROJECT_ROOT / "data" / "raw_link_manifest.json"

STAGES = [
    ("scrape", "Scraping site(s)"),
    ("upload", "Downloading & uploading to S3"),
    ("record_metadata", "Recording metadata"),
    ("dedupe", "Deduplicating"),
    ("expand_zips", "Expanding ZIPs"),
    ("extract_text", "Extracting text"),
    ("transcribe", "Transcribing audio"),
    ("chunk", "Chunking"),
    ("setup_index", "Setting up vector index"),
    ("embed", "Embedding & storing"),
]

_lock = threading.Lock()
_running = False


def _empty_stages() -> list[dict]:
    return [{"stage": key, "label": label, "status": "pending", "detail": None} for key, label in STAGES]


def _write_status(stages: list[dict]) -> None:
    STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATUS_PATH.write_text(json.dumps({"stages": stages}, indent=2), encoding="utf-8")


def get_status() -> dict:
    if not STATUS_PATH.exists():
        return {"stages": _empty_stages()}
    return json.loads(STATUS_PATH.read_text(encoding="utf-8"))


def is_running() -> bool:
    return _running


def _run_scrape_stage(urls: list[str]) -> str:
    all_links: list[dict] = []
    for url in urls:
        html = scrape_documents.fetch_page_html(url)
        links = scrape_documents.extract_document_links(html, url)
        all_links.extend(asdict(link) for link in links)

    if is_test_mode(load_env()):
        all_links = filter_for_test_mode(all_links)

    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(all_links, indent=2), encoding="utf-8")
    return f"{len(all_links)} link(s) from {len(urls)} URL(s)"


def _summarize_upload(results: list[dict]) -> str:
    counts: dict[str, int] = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    parts = ", ".join(f"{count} {status}" for status, count in counts.items())
    return f"{len(results)} file(s): {parts}"


def _run_pipeline(urls: list[str]) -> None:
    global _running
    stages = _empty_stages()
    _write_status(stages)

    def mark(stage_key: str, status: str, detail: str | None = None) -> None:
        for s in stages:
            if s["stage"] == stage_key:
                s["status"] = status
                s["detail"] = detail
        _write_status(stages)

    stage_fns = {
        "scrape": lambda: _run_scrape_stage(urls),
        "upload": lambda: _summarize_upload(upload_documents.run()),
        "record_metadata": lambda: record_metadata.main(),
        "dedupe": lambda: dedupe_documents.main(),
        "expand_zips": lambda: expand_zips.main(),
        "extract_text": lambda: extract_text.main(),
        "transcribe": lambda: transcribe_audio.main(),
        "chunk": lambda: chunk_documents.main(),
        "setup_index": lambda: setup_vector_index.main(),
        "embed": lambda: embed_chunks.main(),
    }

    try:
        for stage_key, _label in STAGES:
            mark(stage_key, "running")
            try:
                result = stage_fns[stage_key]()
                mark(stage_key, "done", detail=str(result) if result else None)
            except (Exception, SystemExit) as error:
                mark(stage_key, "error", detail=str(error))
                traceback.print_exc()
                return
    finally:
        _running = False


def start_pipeline(urls: list[str]) -> bool:
    """Kicks off the pipeline in a background thread. Returns False if a run
    is already in progress (single global run at a time -- fine for a demo)."""
    global _running
    with _lock:
        if _running:
            return False
        _running = True
    thread = threading.Thread(target=_run_pipeline, args=(urls,), daemon=True)
    thread.start()
    return True
