"""
Phase C, Tasks 11-12 (docs/6_TASKS.md): embed every chunk in
data/chunks.json via Titan Embeddings (Task 11) and write it into S3
Vectors (Task 12). Simplest working version: one embed call per chunk,
uploaded in small batches -- no batching/async optimization, this is a POC
over ~400 chunks, not a production pipeline.

Re-runnable: tracks which chunk_ids are already in the index (via
data/embedded_chunk_ids.json) so a re-run only embeds new/changed chunks.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from src.aws_config import client as aws_client
from src.aws_config import load_env
from src.embeddings import embed_text
from src.vectorstore import ensure_index, put_chunks, s3vectors_client

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHUNKS_PATH = PROJECT_ROOT / "data" / "chunks.json"
EMBEDDED_IDS_PATH = PROJECT_ROOT / "data" / "embedded_chunk_ids.json"
BATCH_SIZE = 25


def load_embedded_ids() -> set[str]:
    if EMBEDDED_IDS_PATH.exists():
        return set(json.loads(EMBEDDED_IDS_PATH.read_text(encoding="utf-8")))
    return set()


def save_embedded_ids(ids: set[str]) -> None:
    EMBEDDED_IDS_PATH.write_text(json.dumps(sorted(ids), indent=2), encoding="utf-8")


def main() -> None:
    if not CHUNKS_PATH.exists():
        print(f"{CHUNKS_PATH} not found — run Task 9 first.", file=sys.stderr)
        sys.exit(1)

    config = load_env()
    bedrock_runtime = aws_client("bedrock-runtime", config)
    s3v = s3vectors_client(config)
    ensure_index(s3v, config)

    chunks = json.loads(CHUNKS_PATH.read_text(encoding="utf-8"))
    already_embedded = load_embedded_ids()
    pending = [c for c in chunks if c["chunk_id"] not in already_embedded]

    if not pending:
        print(f"All {len(chunks)} chunk(s) already embedded and in S3 Vectors.")
        return

    print(f"Embedding {len(pending)}/{len(chunks)} chunk(s) (skipping already-done ones)...")
    batch: list[dict] = []
    done = 0
    for chunk in pending:
        embedding = embed_text(bedrock_runtime, chunk["text"])
        # S3 Vectors metadata values must be strings/numbers/booleans/arrays --
        # nullable fields like section_heading/date_posted are often None,
        # which isn't allowed, so drop them rather than send null.
        metadata = {
            k: v for k, v in chunk.items() if k not in ("chunk_id", "text") and v is not None
        }
        metadata["text"] = chunk["text"]
        batch.append({"key": chunk["chunk_id"], "embedding": embedding, "metadata": metadata})

        if len(batch) >= BATCH_SIZE:
            put_chunks(s3v, config, batch)
            already_embedded.update(v["key"] for v in batch)
            done += len(batch)
            print(f"  ...{done}/{len(pending)} written")
            batch = []

    if batch:
        put_chunks(s3v, config, batch)
        already_embedded.update(v["key"] for v in batch)
        done += len(batch)
        print(f"  ...{done}/{len(pending)} written")

    save_embedded_ids(already_embedded)
    print(f"\nDone. {done} chunk(s) newly embedded and written to S3 Vectors.")


if __name__ == "__main__":
    main()
