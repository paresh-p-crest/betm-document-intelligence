"""
Phase B, Task 9 (docs/6_TASKS.md): group each document's extracted units
(Tasks 5/6/8's output in data/extracted/) into ~500-800-token chunks with
overlap, and attach Chunk Record metadata per docs/3_DATA_MODEL.md
(citation_unit_type, citation_unit_value, section_heading,
solicitation_round, date_posted -- the last two denormalized from
data/document_records.json for comparison-query filtering).

Token count is approximated by word count (no tokenizer dependency added
for a POC) -- ~600 words per chunk targets the middle of the 500-800
*token* range closely enough, since English text averages roughly 0.75
words per token.

Chunking works at whole-unit granularity (never splits a unit's text
mid-sentence): consecutive units accumulate until the word target is hit,
with a couple of trailing units carried into the next chunk for overlap. A
change in `sheet` (XLSX) always forces a chunk boundary so one chunk never
mixes rows from two different sheets.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RECORDS_PATH = PROJECT_ROOT / "data" / "document_records.json"
EXTRACTED_DIR = PROJECT_ROOT / "data" / "extracted"
CHUNKS_PATH = PROJECT_ROOT / "data" / "chunks.json"

TARGET_WORDS = 600
OVERLAP_UNITS = 2


def group_units(
    units: list[dict], target_words: int = TARGET_WORDS, overlap_units: int = OVERLAP_UNITS
) -> list[list[dict]]:
    groups: list[list[dict]] = []
    i = 0
    n = len(units)
    while i < n:
        current: list[dict] = []
        word_count = 0
        j = i
        boundary_key = units[i].get("sheet")
        while j < n:
            if units[j].get("sheet") != boundary_key and current:
                break
            current.append(units[j])
            word_count += len(units[j]["text"].split())
            j += 1
            if word_count >= target_words:
                break
        groups.append(current)
        if j >= n:
            break
        i = max(i + 1, j - overlap_units)
    return groups


def citation_value(unit_values: list[str]) -> str:
    """Combine per-unit citation values into one range.

    Most unit values are plain (page "4", paragraph "12"), so combining is
    just "first-last". Timestamp values are themselves already a
    "start-end" range (e.g. "00:10-00:40") -- naively joining two of those
    with another "-" would produce a garbled 4-part string, so each side is
    split first and only the true first-start/last-end survive.
    """
    if len(unit_values) == 1:
        return unit_values[0]
    first = unit_values[0].split("-")[0]
    last = unit_values[-1].split("-")[-1]
    return f"{first}-{last}"


def build_chunks_for_document(document_id: str, units: list[dict], record: dict) -> list[dict]:
    groups = group_units(units)
    chunks = []
    for index, group in enumerate(groups):
        text = "\n\n".join(u["text"] for u in group)
        chunks.append(
            {
                "chunk_id": f"{document_id}_chunk_{index:02d}",
                "document_id": document_id,
                "text": text,
                "citation_unit_type": group[0]["unit_type"],
                "citation_unit_value": citation_value([u["unit_value"] for u in group]),
                "section_heading": group[0].get("sheet"),
                "filename": record.get("filename"),
                "solicitation_round": record.get("solicitation_round"),
                "date_posted": record.get("date_posted"),
            }
        )
    return chunks


def main() -> None:
    if not RECORDS_PATH.exists():
        print(f"{RECORDS_PATH} not found — run Task 3 first.", file=sys.stderr)
        sys.exit(1)
    records = json.loads(RECORDS_PATH.read_text(encoding="utf-8"))
    record_by_id = {r["document_id"]: r for r in records}

    extracted_files = sorted(EXTRACTED_DIR.glob("doc_*.json"))
    if not extracted_files:
        print(f"No extracted documents in {EXTRACTED_DIR} — run Tasks 5/6/8 first.", file=sys.stderr)
        sys.exit(1)

    all_chunks = []
    for path in extracted_files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        document_id = payload["document_id"]
        record = record_by_id.get(document_id)
        if record is None or record.get("status") != "active":
            continue  # stale extraction for a now-merged/removed record
        units = payload["units"]
        if not units:
            continue
        chunks = build_chunks_for_document(document_id, units, record)
        all_chunks.extend(chunks)
        print(f"{document_id}  {payload['filename']}  -> {len(chunks)} chunk(s)")

    CHUNKS_PATH.write_text(json.dumps(all_chunks, indent=2), encoding="utf-8")
    print(f"\n{len(all_chunks)} total chunk(s) from {len(extracted_files)} extracted document(s).")
    print(f"Written to: {CHUNKS_PATH}")


if __name__ == "__main__":
    main()
