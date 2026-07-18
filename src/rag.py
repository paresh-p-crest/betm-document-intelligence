"""
Phase D, Tasks 13-14 (docs/6_TASKS.md): retrieve top-K chunks for a
question (Task 13) and answer it with Claude via Bedrock using the system
prompt in docs/4_PROMPT_SPEC.md section 1 (Task 14).

This is the single most important piece of the whole POC (per direct
client feedback: a working, citation-backed chat is "Phase 1 MOST MOST
important") -- kept deliberately simple: embed question -> query S3
Vectors -> format excerpts -> one Claude call. No conversation memory, no
re-ranking, no query rewriting.
"""
from __future__ import annotations

import json
from pathlib import Path

from src.aws_config import client as aws_client
from src.aws_config import load_env
from src.embeddings import embed_text
from src.vectorstore import query_top_k, s3vectors_client

CHAT_MODEL_ID = "us.anthropic.claude-sonnet-4-5-20250929-v1:0"
TOP_K = 5
MAX_ANSWER_TOKENS = 1000
MAX_COMPARISON_TOKENS = 3000
MAX_CHUNKS_PER_COMPARISON_DOC = 50
CHUNKS_PATH = Path(__file__).resolve().parent.parent / "data" / "chunks.json"

SYSTEM_PROMPT_TEMPLATE = """You are a research assistant for Boston Energy Trading & Marketing (BETM)
analysts. You answer questions about utility and ISO auction documentation
using ONLY the document excerpts provided to you below.

Rules:
1. Only use information present in the provided excerpts. Do not use
   outside knowledge.
2. If the excerpts do not contain enough information to answer, say so
   clearly instead of guessing.
3. Every factual claim must include a citation in this format:
   [Source: {{filename}}, {{citation_unit_type}} {{citation_unit_value}}]
4. If multiple excerpts support one claim, cite all of them.
5. Be concise and precise — analysts are using this for trading decisions.

Document excerpts:
{excerpts}"""

COMPARISON_PROMPT_TEMPLATE = """You are comparing two versions of BETM auction documentation to identify
what changed between them.

Version A excerpts ({date_a}):
{excerpts_a}

Version B excerpts ({date_b}):
{excerpts_b}

Produce a structured summary with three sections:
- Additions: content present in B but not A
- Removals: content present in A but not B
- Modifications: content that changed in meaning or terms

Cite the source document + location for every point, in this format:
[Source: {{filename}}, {{citation_unit_type}} {{citation_unit_value}}]

Only report changes clearly supported by the excerpts. If you're not certain
something changed, say so rather than guessing."""


def retrieve(config: dict, question: str, top_k: int = TOP_K) -> list[dict]:
    bedrock_runtime = aws_client("bedrock-runtime", config)
    s3v = s3vectors_client(config)
    query_embedding = embed_text(bedrock_runtime, question)
    return query_top_k(s3v, config, query_embedding, top_k=top_k)


def format_excerpts(chunks: list[dict]) -> str:
    blocks = []
    for i, chunk in enumerate(chunks, start=1):
        metadata = chunk["metadata"]
        blocks.append(
            f"[Excerpt {i}]\n"
            f"Source: {metadata.get('filename')}\n"
            f"Location: {metadata.get('citation_unit_type')} {metadata.get('citation_unit_value')}\n"
            f"Text: {metadata.get('text')}"
        )
    return "\n\n".join(blocks)


def generate_answer(config: dict, question: str, chunks: list[dict]) -> str:
    bedrock_runtime = aws_client("bedrock-runtime", config)
    system_prompt = SYSTEM_PROMPT_TEMPLATE.format(excerpts=format_excerpts(chunks))
    response = bedrock_runtime.invoke_model(
        modelId=CHAT_MODEL_ID,
        body=json.dumps(
            {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": MAX_ANSWER_TOKENS,
                "system": system_prompt,
                "messages": [{"role": "user", "content": question}],
            }
        ),
        contentType="application/json",
        accept="application/json",
    )
    body = json.loads(response["body"].read())
    return body["content"][0]["text"]


def _load_all_chunks() -> list[dict]:
    return json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))


def list_comparable_documents() -> list[dict]:
    """One entry per document that actually has chunks (i.e. was extracted),
    for populating a "compare A vs B" document picker in the UI."""
    chunks = _load_all_chunks()
    seen: dict[str, dict] = {}
    for chunk in chunks:
        doc_id = chunk["document_id"]
        if doc_id not in seen:
            seen[doc_id] = {
                "document_id": doc_id,
                "filename": chunk["filename"],
                "date_posted": chunk.get("date_posted"),
            }
    return sorted(seen.values(), key=lambda d: d["document_id"])


def suggest_comparison_pair(documents: list[dict]) -> tuple[str, str] | None:
    """Finds the one real comparison example this project was built around
    (RFP Rules vs. its own Addendum) by filename pattern, since document_ids
    can shift if the pipeline is ever re-run from scratch. Shared by both
    UIs (Streamlit and the Next.js frontend's backend) so the heuristic
    lives in one place."""
    doc_a = next(
        (
            d["document_id"]
            for d in documents
            if "RFP Rules" in d["filename"]
            and "Appendix" not in d["filename"]
            and "Addendum" not in d["filename"]
        ),
        None,
    )
    doc_b = next((d["document_id"] for d in documents if "Addendum" in d["filename"]), None)
    return (doc_a, doc_b) if doc_a and doc_b else None


def compare_documents(config: dict, document_id_a: str, document_id_b: str) -> dict:
    """Phase E, Task 16 (docs/6_TASKS.md): compare two *specific, already
    identified* documents (e.g. RFP Rules vs. its own Addendum) using the
    comparison prompt in docs/4_PROMPT_SPEC.md section 2.

    Deliberately different from answer_question(): this loads each
    document's full chunk set directly from data/chunks.json rather than
    doing a similarity search, because we already know exactly which two
    documents to compare -- a semantic top-K search is the wrong tool here
    (it's how a real comparison question can miss the right document, per
    CLAUDE.md's known-issues note)."""
    all_chunks = _load_all_chunks()
    chunks_a = [c for c in all_chunks if c["document_id"] == document_id_a][:MAX_CHUNKS_PER_COMPARISON_DOC]
    chunks_b = [c for c in all_chunks if c["document_id"] == document_id_b][:MAX_CHUNKS_PER_COMPARISON_DOC]
    if not chunks_a or not chunks_b:
        raise ValueError(f"No chunks found for {document_id_a!r} and/or {document_id_b!r}.")

    date_a = chunks_a[0].get("date_posted") or "date unknown"
    date_b = chunks_b[0].get("date_posted") or "date unknown"

    prompt = COMPARISON_PROMPT_TEMPLATE.format(
        date_a=date_a,
        date_b=date_b,
        excerpts_a=format_excerpts([{"metadata": c} for c in chunks_a]),
        excerpts_b=format_excerpts([{"metadata": c} for c in chunks_b]),
    )

    bedrock_runtime = aws_client("bedrock-runtime", config)
    response = bedrock_runtime.invoke_model(
        modelId=CHAT_MODEL_ID,
        body=json.dumps(
            {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": MAX_COMPARISON_TOKENS,
                "messages": [{"role": "user", "content": prompt}],
            }
        ),
        contentType="application/json",
        accept="application/json",
    )
    body = json.loads(response["body"].read())
    comparison_text = body["content"][0]["text"]

    return {
        "comparison": comparison_text,
        "document_a": {"document_id": document_id_a, "filename": chunks_a[0]["filename"], "date_posted": date_a},
        "document_b": {"document_id": document_id_b, "filename": chunks_b[0]["filename"], "date_posted": date_b},
    }


def answer_question(config: dict, question: str, top_k: int = TOP_K) -> dict:
    """Returns {"answer": str, "sources": [chunk, ...]} -- the shape the UI needs."""
    chunks = retrieve(config, question, top_k=top_k)
    answer = generate_answer(config, question, chunks)
    return {"answer": answer, "sources": chunks}


if __name__ == "__main__":
    test_questions = [
        "What is the process for submitting a Part 1 Proposal?",
        "What changed in the RFP Rules between the original and the addendum?",
        "What did the presenter say about the bid submission process in the webcast?",
    ]
    cfg = load_env()
    for q in test_questions:
        print(f"\n{'=' * 80}\nQ: {q}\n{'=' * 80}")
        result = answer_question(cfg, q)
        print(result["answer"])
        print("\n--- Sources ---")
        for s in result["sources"]:
            m = s["metadata"]
            print(f"  [{s['key']}] {m.get('filename')} — {m.get('citation_unit_type')} {m.get('citation_unit_value')} (distance={s['distance']:.4f})")
