"""
Phase A, Task 2 (docs/6_TASKS.md): download each file link from
data/raw_link_manifest.json (produced by Task 1's scraper) and upload it,
unmodified, to the raw S3 bucket.

Scoped to download + upload only — no Document Record persistence (Task 3),
no content hashing/dedup (Task 4), no unzip (Task 7).
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import time
from pathlib import Path

import requests
from botocore.exceptions import BotoCoreError, ClientError

from src.aws_config import load_env, require, s3_client
from src.ingestion.scrape_documents import USER_AGENT

CONNECT_TIMEOUT_SECONDS = 10
READ_TIMEOUT_SECONDS = 60  # max gap between chunks, not total download duration
REQUEST_DELAY_SECONDS = 0.5  # keep request rate low, per docs/2_DATA_FLOW.md step 1
PROGRESS_INTERVAL_SECONDS = 15  # some source files are large and slow (~20-50 KB/s
                                # observed for the webcast audio) -- print progress so
                                # a long download doesn't look like a hang

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = PROJECT_ROOT / "data" / "raw_link_manifest.json"
RESULTS_PATH = PROJECT_ROOT / "data" / "upload_results.json"
S3_KEY_PREFIX = "raw/"


MAX_DOWNLOAD_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 3


def _download_attempt(url: str) -> bytes:
    response = requests.get(
        url,
        headers={"User-Agent": USER_AGENT},
        timeout=(CONNECT_TIMEOUT_SECONDS, READ_TIMEOUT_SECONDS),
        stream=True,
    )
    response.raise_for_status()
    total_size = int(response.headers.get("Content-Length", 0))

    buffer = io.BytesIO()
    downloaded = 0
    start = last_report = time.monotonic()
    for chunk in response.iter_content(chunk_size=65536):
        buffer.write(chunk)
        downloaded += len(chunk)
        now = time.monotonic()
        if now - last_report >= PROGRESS_INTERVAL_SECONDS:
            elapsed = now - start
            rate_kb_s = (downloaded / 1024) / elapsed if elapsed > 0 else 0
            if total_size:
                print(
                    f"    ...{downloaded / 1_048_576:.1f}/{total_size / 1_048_576:.1f} MB "
                    f"({rate_kb_s:.0f} KB/s)",
                    flush=True,
                )
            else:
                print(f"    ...{downloaded / 1_048_576:.1f} MB ({rate_kb_s:.0f} KB/s)", flush=True)
            last_report = now
    return buffer.getvalue()


def download_file(url: str) -> bytes:
    # The source site occasionally resets the connection mid-transfer
    # (observed during Task 2 testing, especially under concurrent
    # requests) -- a couple of quick retries clears most of these.
    last_error: requests.RequestException | None = None
    for attempt in range(1, MAX_DOWNLOAD_ATTEMPTS + 1):
        try:
            return _download_attempt(url)
        except requests.RequestException as error:
            last_error = error
            if attempt < MAX_DOWNLOAD_ATTEMPTS:
                print(
                    f"    retry {attempt}/{MAX_DOWNLOAD_ATTEMPTS - 1} after error: {error}",
                    flush=True,
                )
                time.sleep(RETRY_BACKOFF_SECONDS)
    assert last_error is not None
    raise last_error


def already_uploaded(client, bucket_name: str, s3_key: str) -> bool:
    try:
        client.head_object(Bucket=bucket_name, Key=s3_key)
        return True
    except ClientError as error:
        if error.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
            return False
        raise


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--skip-extensions",
        default="",
        help=(
            "Comma-separated file extensions to defer to a later run (e.g. "
            "'m4a' to let a large, slow-downloading file be handled by a "
            "separate/later invocation without blocking everything queued "
            "behind it in this one)."
        ),
    )
    return parser.parse_args()


def run(skip_extensions: frozenset[str] = frozenset()) -> list[dict]:
    """Core logic, callable directly (e.g. from backend/pipeline.py) without
    going through argv -- `main()` below is just the CLI entrypoint that
    parses `--skip-extensions` and calls this."""
    config = load_env()
    bucket_name = require(config, "S3_RAW_BUCKET_NAME")
    client = s3_client(config)

    try:
        client.head_bucket(Bucket=bucket_name)
    except (ClientError, BotoCoreError) as error:
        print(
            f"Cannot access bucket {bucket_name!r}: {error}\n"
            "Create it (or fix S3_RAW_BUCKET_NAME in .env) before running Task 2.",
            file=sys.stderr,
        )
        sys.exit(1)

    if not MANIFEST_PATH.exists():
        print(
            f"Manifest not found: {MANIFEST_PATH} — run Task 1's scraper first.",
            file=sys.stderr,
        )
        sys.exit(1)
    links = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))

    results = []
    for i, link in enumerate(links, start=1):
        filename = link["filename"]
        source_url = link["source_url"]
        s3_key = f"{S3_KEY_PREFIX}{filename}"

        record = {
            "filename": filename,
            "source_url": source_url,
            "s3_bucket": bucket_name,
            "s3_key": s3_key,
        }

        extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if extension in skip_extensions:
            print(f"[{i}/{len(links)}] {filename} -- deferred (.{extension}), skipping this run", flush=True)
            record["status"] = "deferred"
            results.append(record)
            continue

        if already_uploaded(client, bucket_name, s3_key):
            print(f"[{i}/{len(links)}] {filename} -- already in S3, skipping", flush=True)
            record["status"] = "already_uploaded"
            results.append(record)
            continue

        print(f"[{i}/{len(links)}] {filename}", flush=True)
        try:
            content = download_file(source_url)
            client.put_object(Bucket=bucket_name, Key=s3_key, Body=content)
            record["status"] = "uploaded"
            record["size_bytes"] = len(content)
            print(f"    uploaded ({len(content) / 1_048_576:.1f} MB)", flush=True)
        except (requests.RequestException, ClientError, BotoCoreError) as error:
            print(f"  FAILED: {error}", file=sys.stderr, flush=True)
            record["status"] = "failed"
            record["error"] = str(error)
        results.append(record)
        time.sleep(REQUEST_DELAY_SECONDS)

    RESULTS_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")

    ok_statuses = {"uploaded", "already_uploaded", "deferred"}
    succeeded = sum(1 for r in results if r["status"] in ok_statuses)
    failed = len(results) - succeeded
    print(
        f"\n{succeeded}/{len(results)} file(s) accounted for in "
        f"s3://{bucket_name}/{S3_KEY_PREFIX} (uploaded this run, already present, or deliberately deferred)"
    )
    print(f"Results written to: {RESULTS_PATH}")
    if failed:
        print(f"{failed} file(s) failed — see {RESULTS_PATH}", file=sys.stderr)
        sys.exit(1)

    return results


def main() -> None:
    args = parse_args()
    skip_extensions = frozenset(
        ext.strip().lower().lstrip(".")
        for ext in args.skip_extensions.split(",")
        if ext.strip()
    )
    run(skip_extensions)


if __name__ == "__main__":
    main()
