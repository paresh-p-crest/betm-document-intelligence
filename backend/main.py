"""
FastAPI backend for the BETM Document Intelligence UI (frontend/). A thin
orchestration + HTTP layer only -- all real logic lives in src/*.py, already
verified working end to end via the CLI/Streamlit path.

Run: uvicorn backend.main:app --reload --port 8000
"""
from __future__ import annotations

import traceback

from botocore.exceptions import ClientError, NoCredentialsError
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend import pipeline
from src.aws_config import load_env, update_env_file
from src.ingestion.scrape_documents import DEFAULT_SOURCE_URL
from src.rag import (
    answer_question,
    compare_documents,
    list_comparable_documents,
    suggest_comparison_pair,
)
from src.test_mode import is_test_mode

app = FastAPI(title="BETM Document Intelligence API")

# Comma-separated list of allowed frontend origins, e.g.
# "https://betm-document-intelligence.vercel.app,http://localhost:3000" --
# set ALLOWED_ORIGINS in Railway's Variables tab (or .env locally) to the
# real deployed frontend URL(s). Defaults to the local dev origin only, so
# nothing needs to change to keep running locally.
_startup_config = load_env()
_allowed_origins = [
    origin.strip()
    for origin in (_startup_config.get("ALLOWED_ORIGINS") or "http://localhost:3000").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Without this, an unhandled exception inside a route (e.g. an AWS call
# failing) is caught by Starlette's default ServerErrorMiddleware, which
# sits *outside* CORSMiddleware -- so the resulting 500 response has no
# Access-Control-Allow-Origin header, the browser refuses to expose it to
# JS, and fetch() reports a generic "NetworkError" instead of the real
# error. Registering handlers here keeps the response inside the normal
# middleware stack so CORS headers still get attached, and gives a
# specific, actionable message for the AWS-credential-expiry case in
# particular (the one that's actually bitten us this session).
@app.exception_handler(ClientError)
async def aws_client_error_handler(request: Request, exc: ClientError):
    error_code = exc.response.get("Error", {}).get("Code", "")
    message = exc.response.get("Error", {}).get("Message", str(exc))
    if "Expired" in error_code or "expired" in message.lower():
        detail = (
            f"AWS credentials have expired ({error_code}): {message}. "
            "Refresh them on the Settings page (or in .env directly) -- "
            "no restart needed, the next request picks up the change."
        )
    else:
        detail = f"AWS error ({error_code}): {message}"
    traceback.print_exc()
    return JSONResponse(status_code=503, content={"detail": detail})


@app.exception_handler(NoCredentialsError)
async def aws_no_credentials_handler(request: Request, exc: NoCredentialsError):
    traceback.print_exc()
    return JSONResponse(
        status_code=503,
        content={"detail": "No AWS credentials found. Check .env against .env.example."},
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    traceback.print_exc()
    return JSONResponse(status_code=500, content={"detail": f"Internal error: {exc}"})

SAMPLE_QUESTIONS = [
    "What is the process for submitting a Part 1 Proposal?",
    "What changed in the RFP Rules between the original and the addendum?",
    "What did the presenter say about the bid submission process in the webcast?",
]


class RunPipelineRequest(BaseModel):
    urls: list[str]


class ChatRequest(BaseModel):
    question: str


class CompareRequest(BaseModel):
    document_id_a: str
    document_id_b: str


class SettingsUpdateRequest(BaseModel):
    aws_region: str | None = None
    aws_access_key_id: str | None = None
    aws_secret_access_key: str | None = None
    aws_session_token: str | None = None
    s3_raw_bucket_name: str | None = None
    s3_vectors_bucket_name: str | None = None
    s3_vectors_index_name: str | None = None
    source_documents_url: str | None = None
    test_mode: bool | None = None


@app.get("/api/config")
def get_config():
    return {"test_mode": is_test_mode(load_env()), "default_url": DEFAULT_SOURCE_URL}


@app.get("/api/sample-questions")
def get_sample_questions():
    return {"questions": SAMPLE_QUESTIONS}


@app.post("/api/pipeline/run")
def run_pipeline(request: RunPipelineRequest):
    urls = [u.strip() for u in request.urls if u.strip()]
    if not urls:
        raise HTTPException(status_code=400, detail="At least one URL is required.")
    started = pipeline.start_pipeline(urls)
    if not started:
        raise HTTPException(status_code=409, detail="A pipeline run is already in progress.")
    return {"status": "started"}


@app.get("/api/pipeline/status")
def get_pipeline_status():
    status = pipeline.get_status()
    status["running"] = pipeline.is_running()
    return status


@app.post("/api/chat")
def chat(request: ChatRequest):
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    config = load_env()
    result = answer_question(config, request.question)
    return {
        "answer": result["answer"],
        "sources": [
            {
                "chunk_id": s["key"],
                "filename": s["metadata"].get("filename"),
                "citation_unit_type": s["metadata"].get("citation_unit_type"),
                "citation_unit_value": s["metadata"].get("citation_unit_value"),
                "distance": s["distance"],
            }
            for s in result["sources"]
        ],
    }


@app.get("/api/documents")
def get_documents():
    """Phase E, Task 16: document list for a "compare A vs B" picker, with
    a suggested default pair (see suggest_comparison_pair)."""
    documents = list_comparable_documents()
    pair = suggest_comparison_pair(documents)

    return {
        "documents": documents,
        "suggested_pair": (
            {"document_id_a": pair[0], "document_id_b": pair[1]} if pair else None
        ),
    }


@app.post("/api/compare")
def compare(request: CompareRequest):
    config = load_env()
    try:
        return compare_documents(config, request.document_id_a, request.document_id_b)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@app.get("/api/settings")
def get_settings():
    """Never returns actual secret values -- only whether each is set --
    so a credential never round-trips back into the browser. Non-secret
    fields (region, bucket/index names, URL, test mode) are returned as-is
    since there's nothing sensitive about them."""
    config = load_env()
    return {
        "aws_region": config.get("AWS_REGION") or "",
        "aws_access_key_id_set": bool(config.get("AWS_ACCESS_KEY_ID")),
        "aws_secret_access_key_set": bool(config.get("AWS_SECRET_ACCESS_KEY")),
        "aws_session_token_set": bool(config.get("AWS_SESSION_TOKEN")),
        "s3_raw_bucket_name": config.get("S3_RAW_BUCKET_NAME") or "",
        "s3_vectors_bucket_name": config.get("S3_VECTORS_BUCKET_NAME") or "",
        "s3_vectors_index_name": config.get("S3_VECTORS_INDEX_NAME") or "",
        "source_documents_url": config.get("SOURCE_DOCUMENTS_URL") or DEFAULT_SOURCE_URL,
        "test_mode": is_test_mode(config),
    }


@app.post("/api/settings")
def update_settings(request: SettingsUpdateRequest):
    """Writes straight into .env. Secret fields (access key/secret key/
    session token) are only overwritten if a non-empty value was sent --
    leaving them blank in the form keeps the existing value, so you're
    never forced to re-enter every credential just to flip TEST_MODE."""
    updates: dict[str, str] = {}
    if request.aws_region is not None:
        updates["AWS_REGION"] = request.aws_region
    if request.aws_access_key_id:
        updates["AWS_ACCESS_KEY_ID"] = request.aws_access_key_id
    if request.aws_secret_access_key:
        updates["AWS_SECRET_ACCESS_KEY"] = request.aws_secret_access_key
    if request.aws_session_token:
        updates["AWS_SESSION_TOKEN"] = request.aws_session_token
    if request.s3_raw_bucket_name is not None:
        updates["S3_RAW_BUCKET_NAME"] = request.s3_raw_bucket_name
    if request.s3_vectors_bucket_name is not None:
        updates["S3_VECTORS_BUCKET_NAME"] = request.s3_vectors_bucket_name
    if request.s3_vectors_index_name is not None:
        updates["S3_VECTORS_INDEX_NAME"] = request.s3_vectors_index_name
    if request.source_documents_url is not None:
        updates["SOURCE_DOCUMENTS_URL"] = request.source_documents_url
    if request.test_mode is not None:
        updates["TEST_MODE"] = "true" if request.test_mode else "false"

    if not updates:
        raise HTTPException(status_code=400, detail="No settings provided.")

    update_env_file(updates)
    return {"status": "saved", "updated_keys": sorted(updates.keys())}
