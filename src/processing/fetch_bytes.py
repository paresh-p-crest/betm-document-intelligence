"""
Fetch a Document Record's raw bytes, regardless of whether it's a
standalone object in the raw S3 bucket or a file that only exists nested
inside a ZIP (see Task 7 / expand_zips.py) -- the latter has no S3 object
of its own, so its bytes are re-derived by re-walking the parent zip.
"""
from __future__ import annotations

from src.processing.unzip import walk_zip

S3_KEY_PREFIX = "raw/"


def get_document_bytes(client, bucket_name: str, record: dict) -> bytes:
    source_zip = record.get("source_zip")
    if not source_zip:
        s3_key = f"{S3_KEY_PREFIX}{record['filename']}"
        return client.get_object(Bucket=bucket_name, Key=s3_key)["Body"].read()

    zip_key = f"{S3_KEY_PREFIX}{source_zip}"
    zip_bytes = client.get_object(Bucket=bucket_name, Key=zip_key)["Body"].read()
    members = dict(walk_zip(zip_bytes, path_prefix=f"{source_zip}/"))
    if record["filename"] not in members:
        raise KeyError(f"{record['filename']!r} not found inside {source_zip!r}")
    return members[record["filename"]]
