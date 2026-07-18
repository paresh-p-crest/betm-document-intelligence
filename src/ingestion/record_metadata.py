"""
Phase A, Task 3 (docs/6_TASKS.md): record basic Document Record metadata
(docs/3_DATA_MODEL.md section 1) for every file that has actually landed in
the raw S3 bucket so far.

Deliberately incremental/re-runnable: Task 2's upload is a slow background
process (the webcast audio in particular), so this script only creates
records for filenames it finds in S3 right now, leaves already-recorded
filenames untouched (stable document_id across reruns), and reports which
manifest entries are still pending. Re-run it later to pick up the rest.

Scoped to "basic metadata" only, per Task 3's own wording — no content hash
/ alias_filenames (that's Task 4) and no text extraction (Task 5+).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from src.aws_config import load_env, require, s3_client

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = PROJECT_ROOT / "data" / "raw_link_manifest.json"
RECORDS_PATH = PROJECT_ROOT / "data" / "document_records.json"
S3_KEY_PREFIX = "raw/"

SOLICITATION_PROGRAM = "DSP VI"  # confirmed via sample PDF body text + live page
MONTH_YEAR_RE = re.compile(
    r"(January|February|March|April|May|June|July|August|September|October|"
    r"November|December)\s+(20\d{2})",
    re.IGNORECASE,
)


def derive_solicitation_round(section: str | None) -> str | None:
    if not section:
        return None
    match = MONTH_YEAR_RE.search(section)
    if not match:
        return None
    return f"{SOLICITATION_PROGRAM} - {match.group(1).title()} {match.group(2)}"


def file_type_from_filename(filename: str) -> str:
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


def next_document_id(existing_records: list[dict]) -> str:
    max_n = 0
    for record in existing_records:
        match = re.match(r"doc_(\d+)$", record["document_id"])
        if match:
            max_n = max(max_n, int(match.group(1)))
    return f"doc_{max_n + 1:05d}"


def load_manifest_by_filename() -> dict[str, dict]:
    links = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return {link["filename"]: link for link in links}


def load_existing_records() -> list[dict]:
    if RECORDS_PATH.exists():
        return json.loads(RECORDS_PATH.read_text(encoding="utf-8"))
    return []


def main() -> None:
    if not MANIFEST_PATH.exists():
        print(f"Manifest not found: {MANIFEST_PATH} — run Task 1 first.", file=sys.stderr)
        sys.exit(1)

    config = load_env()
    bucket_name = require(config, "S3_RAW_BUCKET_NAME")
    client = s3_client(config)

    manifest_by_filename = load_manifest_by_filename()
    records = load_existing_records()
    known_filenames = {record["filename"] for record in records}

    uploaded_filenames = []
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket_name, Prefix=S3_KEY_PREFIX):
        for obj in page.get("Contents", []):
            filename = obj["Key"][len(S3_KEY_PREFIX):]
            if not filename:
                continue
            uploaded_filenames.append((filename, obj["LastModified"]))

    new_count = 0
    for filename, last_modified in uploaded_filenames:
        if filename in known_filenames:
            continue
        manifest_entry = manifest_by_filename.get(filename)
        if manifest_entry is None:
            print(
                f"WARNING: {filename!r} is in S3 but not in the Task 1 manifest — skipping.",
                file=sys.stderr,
            )
            continue

        record = {
            "document_id": next_document_id(records),
            "filename": filename,
            "source_url": manifest_entry["source_url"],
            "file_type": file_type_from_filename(filename),
            "solicitation_round": derive_solicitation_round(manifest_entry.get("section")),
            "date_posted": manifest_entry.get("date_posted"),
            "date_scraped": last_modified.isoformat(),
            "version_hash": None,  # filled in by Task 4
            "alias_filenames": [],  # filled in by Task 4
        }
        records.append(record)
        known_filenames.add(filename)
        new_count += 1
        print(f"+ {record['document_id']}  {filename}")

    records.sort(key=lambda r: r["document_id"])
    RECORDS_PATH.write_text(json.dumps(records, indent=2), encoding="utf-8")

    all_manifest_filenames = set(manifest_by_filename.keys())
    recorded_filenames = {r["filename"] for r in records}
    pending = sorted(all_manifest_filenames - recorded_filenames)

    print(f"\n{new_count} new record(s) created this run.")
    print(f"{len(records)}/{len(all_manifest_filenames)} manifest entries now recorded.")
    if pending:
        print(f"{len(pending)} still pending (not yet uploaded to S3) — re-run later:")
        for filename in pending:
            print(f"  - {filename}")
    print(f"Records written to: {RECORDS_PATH}")


if __name__ == "__main__":
    main()
