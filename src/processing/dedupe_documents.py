"""
Phase B, Task 4 (docs/6_TASKS.md): compute a content hash per file in
data/document_records.json (populated by Task 3), then collapse any
records that share a hash into a single active Document Record with the
others recorded as `alias_filenames` -- per docs/2_DATA_FLOW.md step 1b,
filename similarity must never be used to decide this, only the hash.

Records merged this way are kept (not deleted) with `status: "alias"` and
`alias_of: <primary document_id>` for a full audit trail; downstream tasks
(5+) should only process records with `status == "active"`.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from src.aws_config import load_env, require, s3_client

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RECORDS_PATH = PROJECT_ROOT / "data" / "document_records.json"
S3_KEY_PREFIX = "raw/"  # matches src/ingestion/upload_documents.py


def load_records() -> list[dict]:
    if not RECORDS_PATH.exists():
        print(f"{RECORDS_PATH} not found — run Task 3 first.", file=sys.stderr)
        sys.exit(1)
    return json.loads(RECORDS_PATH.read_text(encoding="utf-8"))


def compute_hashes(records: list[dict], client, bucket_name: str) -> int:
    """Fill in version_hash for any active record missing one. Returns count hashed."""
    hashed = 0
    for record in records:
        if record.get("status") != "active":
            continue
        if record.get("version_hash"):
            continue
        s3_key = f"{S3_KEY_PREFIX}{record['filename']}"
        response = client.get_object(Bucket=bucket_name, Key=s3_key)
        content = response["Body"].read()
        record["version_hash"] = hashlib.sha256(content).hexdigest()
        hashed += 1
        print(f"  hashed {record['document_id']}  {record['filename']}")
    return hashed


def document_id_number(document_id: str) -> int:
    match = re.match(r"doc_(\d+)$", document_id)
    return int(match.group(1)) if match else 0


def dedupe(records: list[dict]) -> int:
    """Collapse records sharing a version_hash. Returns count of new merges made."""
    by_hash: dict[str, list[dict]] = {}
    for record in records:
        if record.get("status") != "active":
            continue
        by_hash.setdefault(record["version_hash"], []).append(record)

    merges = 0
    for content_hash, group in by_hash.items():
        if len(group) < 2:
            continue
        group.sort(key=lambda r: document_id_number(r["document_id"]))
        primary, *duplicates = group
        for duplicate in duplicates:
            if duplicate["filename"] not in primary["alias_filenames"]:
                primary["alias_filenames"].append(duplicate["filename"])
                merges += 1
            duplicate["status"] = "alias"
            duplicate["alias_of"] = primary["document_id"]
            print(
                f"  MERGE: {duplicate['document_id']} ({duplicate['filename']}) "
                f"-> alias of {primary['document_id']} ({primary['filename']}) "
                f"[hash {content_hash[:12]}...]"
            )
    return merges


def main() -> None:
    config = load_env()
    bucket_name = require(config, "S3_RAW_BUCKET_NAME")
    client = s3_client(config)

    records = load_records()
    for record in records:
        record.setdefault("status", "active")
        record.setdefault("alias_filenames", [])

    print("Computing content hashes...")
    hashed_count = compute_hashes(records, client, bucket_name)

    print("Checking for duplicate content...")
    merge_count = dedupe(records)

    RECORDS_PATH.write_text(json.dumps(records, indent=2), encoding="utf-8")

    active = sum(1 for r in records if r["status"] == "active")
    aliases = sum(1 for r in records if r["status"] == "alias")
    print(f"\n{hashed_count} file(s) newly hashed this run.")
    print(f"{merge_count} new alias merge(s) this run.")
    print(f"{active} active document(s), {aliases} alias(es), {len(records)} total records.")
    print(f"Updated: {RECORDS_PATH}")


if __name__ == "__main__":
    main()
