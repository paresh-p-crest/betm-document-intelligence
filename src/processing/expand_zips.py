"""
Phase B, Task 7 (docs/6_TASKS.md): expand every active ZIP Document Record
into one child Document Record per file found inside it, however deeply
nested (subfolders 2+ levels deep, or a zip-in-a-zip), using
src/processing/unzip.py's recursive walk.

The zip's own record is relabeled status="container" -- a zip has no
citable text of its own; its expanded children are the real documents.
Children inherit solicitation_round/date_posted from the parent zip (the
site only gives us metadata at the zip level) and store `source_zip` so
their bytes can be re-derived later without a separate S3 upload -- see
fetch_bytes.py. A citation to one of these looks like
"P1 Inserts_DS9.zip/Additional Inserts/P1-10 ... Insert.docx" so the
provenance through the zip is never lost.

Re-runs dedupe across the enlarged record set afterward: the same insert
boilerplate is plausibly shipped in more than one bidder-category zip, and
that can only be caught once the inner files are hashed individually.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

from src.aws_config import load_env, require, s3_client
from src.processing.dedupe_documents import dedupe
from src.processing.unzip import walk_zip

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RECORDS_PATH = PROJECT_ROOT / "data" / "document_records.json"
S3_KEY_PREFIX = "raw/"


def document_id_number(document_id: str) -> int:
    match = re.match(r"doc_(\d+)$", document_id)
    return int(match.group(1)) if match else 0


def next_document_id(records: list[dict]) -> str:
    max_n = max((document_id_number(r["document_id"]) for r in records), default=0)
    return f"doc_{max_n + 1:05d}"


def file_type_from_filename(filename: str) -> str:
    return filename.rsplit(".", 1)[-1].lower() if "." in filename else ""


def main() -> None:
    if not RECORDS_PATH.exists():
        print(f"{RECORDS_PATH} not found — run Tasks 3/4 first.", file=sys.stderr)
        sys.exit(1)

    config = load_env()
    bucket_name = require(config, "S3_RAW_BUCKET_NAME")
    client = s3_client(config)

    records = json.loads(RECORDS_PATH.read_text(encoding="utf-8"))
    known_filenames = {r["filename"] for r in records}

    zip_records = [
        r for r in records if r["status"] == "active" and r["file_type"] == "zip"
    ]

    new_count = 0
    for zip_record in zip_records:
        s3_key = f"{S3_KEY_PREFIX}{zip_record['filename']}"
        data = client.get_object(Bucket=bucket_name, Key=s3_key)["Body"].read()
        members = walk_zip(data, path_prefix=f"{zip_record['filename']}/")

        for member_path, member_bytes in members:
            if member_path in known_filenames:
                continue
            record = {
                "document_id": next_document_id(records),
                "filename": member_path,
                "source_url": zip_record["source_url"],
                "source_zip": zip_record["filename"],
                "file_type": file_type_from_filename(member_path),
                "solicitation_round": zip_record["solicitation_round"],
                "date_posted": zip_record["date_posted"],
                "date_scraped": zip_record["date_scraped"],
                "version_hash": hashlib.sha256(member_bytes).hexdigest(),
                "alias_filenames": [],
                "status": "active",
            }
            records.append(record)
            known_filenames.add(member_path)
            new_count += 1
            print(f"+ {record['document_id']}  {member_path}")

        zip_record["status"] = "container"
        print(f"  {zip_record['document_id']}  {zip_record['filename']} -> container")

    print("\nRe-checking for duplicate content across the enlarged record set...")
    merge_count = dedupe(records)

    RECORDS_PATH.write_text(json.dumps(records, indent=2), encoding="utf-8")

    active = sum(1 for r in records if r["status"] == "active")
    containers = sum(1 for r in records if r["status"] == "container")
    aliases = sum(1 for r in records if r["status"] == "alias")
    print(f"\n{new_count} new child record(s) created from {len(zip_records)} zip(s) this run.")
    print(f"{merge_count} new alias merge(s) found this run.")
    print(f"{active} active, {containers} container(s), {aliases} alias(es), {len(records)} total.")
    print(f"Updated: {RECORDS_PATH}")


if __name__ == "__main__":
    main()
