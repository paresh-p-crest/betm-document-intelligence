"""
Phase B, Task 8 (docs/6_TASKS.md): transcribe MP3/M4A/Windows Media
Document Records via Amazon Transcribe, then convert the result into the
same "list of citable units" shape Tasks 5/6 produce, using a timestamp
range per unit (docs/2_DATA_FLOW.md step 2b) instead of a page/paragraph/
row.

Only the webcast .m4a exists among current active documents. Amazon
Transcribe's MediaFormat enum has no "m4a" value -- m4a is an MPEG-4 audio
container, so this passes MediaFormat="mp4", matching docs/6_TASKS.md
Task 8's own note that the site labels this format inconsistently (m4a on
the live page, mp4 on archive pages) and that detection should be by
container/content, not by trusting the extension.

Transcribe is an async job: this starts the job (if not already running)
and polls until it completes, since there's no other way to be notified.
Consecutive words from the standard Transcribe JSON output are grouped into
~30-second buckets to form a manageable number of citable sub-units,
analogous to how Tasks 5/6 treat a page/paragraph/row as the raw sub-unit
Task 9 later groups into chunks.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from botocore.exceptions import ClientError

from src.aws_config import client as aws_client
from src.aws_config import load_env, require, s3_client

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RECORDS_PATH = PROJECT_ROOT / "data" / "document_records.json"
EXTRACTED_DIR = PROJECT_ROOT / "data" / "extracted"
S3_KEY_PREFIX = "raw/"
TRANSCRIPT_OUTPUT_PREFIX = "transcripts/"
POLL_INTERVAL_SECONDS = 20
SEGMENT_SECONDS = 30.0

# m4a is an MPEG-4 audio container -> Transcribe's MediaFormat is "mp4".
# wma/wmv (Windows Media) aren't in Transcribe's supported MediaFormat enum
# at all -- flagged as unsupported rather than silently guessed.
MEDIA_FORMAT_BY_EXTENSION = {
    "m4a": "mp4",
    "mp3": "mp3",
    "mp4": "mp4",
    "wav": "wav",
}
TRANSCRIBABLE_EXTENSIONS = {"m4a", "mp3", "mp4", "wav", "wma", "wmv"}


def job_name_for(document_id: str) -> str:
    return f"betm-poc-{document_id}"


def get_existing_job(transcribe_client, job_name: str) -> dict | None:
    try:
        response = transcribe_client.get_transcription_job(TranscriptionJobName=job_name)
        return response["TranscriptionJob"]
    except ClientError as error:
        if error.response["Error"]["Code"] in ("NotFoundException", "BadRequestException"):
            return None
        raise


def start_job(transcribe_client, bucket_name: str, record: dict) -> dict:
    media_format = MEDIA_FORMAT_BY_EXTENSION.get(record["file_type"])
    if media_format is None:
        raise ValueError(
            f"{record['filename']!r} has file_type {record['file_type']!r}, which "
            "Amazon Transcribe's MediaFormat enum doesn't support."
        )
    job_name = job_name_for(record["document_id"])
    media_uri = f"s3://{bucket_name}/{S3_KEY_PREFIX}{record['filename']}"
    transcribe_client.start_transcription_job(
        TranscriptionJobName=job_name,
        Media={"MediaFileUri": media_uri},
        MediaFormat=media_format,
        LanguageCode="en-US",
        OutputBucketName=bucket_name,
        OutputKey=f"{TRANSCRIPT_OUTPUT_PREFIX}{job_name}.json",
    )
    print(f"  started Transcribe job {job_name} for {media_uri}", flush=True)
    return get_existing_job(transcribe_client, job_name)


def wait_for_job(transcribe_client, job_name: str) -> dict:
    while True:
        job = get_existing_job(transcribe_client, job_name)
        status = job["TranscriptionJobStatus"]
        if status in ("COMPLETED", "FAILED"):
            return job
        print(f"  ...{job_name} status: {status}", flush=True)
        time.sleep(POLL_INTERVAL_SECONDS)


def format_timestamp(seconds: float) -> str:
    minutes, secs = divmod(int(seconds), 60)
    return f"{minutes:02d}:{secs:02d}"


def transcript_to_units(transcript_json: dict) -> list[dict]:
    items = transcript_json["results"]["items"]
    units: list[dict] = []
    bucket_words: list[str] = []
    bucket_start: float | None = None
    bucket_end: float | None = None

    def flush():
        if bucket_words:
            text = "".join(
                (f" {w}" if not w[0] in ".,!?" and i else w)
                for i, w in enumerate(bucket_words)
            ).strip()
            units.append(
                {
                    "unit_type": "timestamp",
                    "unit_value": f"{format_timestamp(bucket_start)}-{format_timestamp(bucket_end)}",
                    "text": text,
                }
            )

    for item in items:
        if item["type"] == "pronunciation":
            start = float(item["start_time"])
            end = float(item["end_time"])
            if bucket_start is None:
                bucket_start = start
            if bucket_end is not None and start - bucket_start >= SEGMENT_SECONDS:
                flush()
                bucket_words = []
                bucket_start = start
            bucket_end = end
            bucket_words.append(item["alternatives"][0]["content"])
        else:  # punctuation item -- no start/end_time, attaches to previous word
            if bucket_words:
                bucket_words.append(item["alternatives"][0]["content"])

    flush()
    return units


def main() -> None:
    if not RECORDS_PATH.exists():
        print(f"{RECORDS_PATH} not found — run Tasks 3/4 first.", file=sys.stderr)
        sys.exit(1)

    config = load_env()
    bucket_name = require(config, "S3_RAW_BUCKET_NAME")
    s3 = s3_client(config)
    transcribe = aws_client("transcribe", config)

    records = json.loads(RECORDS_PATH.read_text(encoding="utf-8"))
    EXTRACTED_DIR.mkdir(parents=True, exist_ok=True)

    processed = 0
    for record in records:
        if record["status"] != "active":
            continue
        if record["file_type"] not in TRANSCRIBABLE_EXTENSIONS:
            continue

        output_path = EXTRACTED_DIR / f"{record['document_id']}.json"
        if output_path.exists():
            continue

        print(f"[{record['document_id']}] {record['filename']}")
        job_name = job_name_for(record["document_id"])
        job = get_existing_job(transcribe, job_name)
        if job is None:
            job = start_job(transcribe, bucket_name, record)
        job = wait_for_job(transcribe, job["TranscriptionJobName"])

        if job["TranscriptionJobStatus"] == "FAILED":
            print(f"  FAILED: {job.get('FailureReason')}", file=sys.stderr)
            continue

        output_key = f"{TRANSCRIPT_OUTPUT_PREFIX}{job_name}.json"
        transcript_obj = s3.get_object(Bucket=bucket_name, Key=output_key)
        transcript_json = json.loads(transcript_obj["Body"].read())
        units = transcript_to_units(transcript_json)

        output_path.write_text(
            json.dumps(
                {"document_id": record["document_id"], "filename": record["filename"], "units": units},
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"  transcribed: {len(units)} unit(s)")
        processed += 1

    print(f"\n{processed} audio/video document(s) transcribed this run.")


if __name__ == "__main__":
    main()
