"""
Phase E, Task 17 (docs/6_TASKS.md): manually re-run the scrape once, diff
the file list against the previous run, and describe how a daily
EventBridge trigger would automate this in production.

Deliberately a "lighter... stub is OK" implementation per Phase E's own
heading: a real diff (not simulated), run once by hand here, rather than a
live scheduled job -- see the printed note at the end for how that would
actually be wired up in production.

Always does a full scrape regardless of TEST_MODE (which only exists to
speed up UI iteration) -- change detection needs the real file list, not a
capped dev subset.
"""
from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from src.aws_config import load_env
from src.ingestion.scrape_documents import (
    DEFAULT_SOURCE_URL,
    extract_document_links,
    fetch_page_html,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = PROJECT_ROOT / "data" / "raw_link_manifest.json"
PREVIOUS_SNAPSHOT_PATH = PROJECT_ROOT / "data" / "raw_link_manifest_previous.json"


def scrape_now(source_url: str) -> list[dict]:
    html = fetch_page_html(source_url)
    links = extract_document_links(html, source_url)
    return [asdict(link) for link in links]


def diff_manifests(previous: list[dict], current: list[dict]) -> dict:
    previous_by_filename = {link["filename"]: link for link in previous}
    current_by_filename = {link["filename"]: link for link in current}

    added = [f for f in current_by_filename if f not in previous_by_filename]
    removed = [f for f in previous_by_filename if f not in current_by_filename]
    changed_dates = [
        f
        for f in current_by_filename
        if f in previous_by_filename
        and current_by_filename[f].get("date_posted") != previous_by_filename[f].get("date_posted")
    ]
    return {"added": sorted(added), "removed": sorted(removed), "changed_dates": sorted(changed_dates)}


def main() -> None:
    config = load_env()
    source_url = config.get("SOURCE_DOCUMENTS_URL") or DEFAULT_SOURCE_URL

    if MANIFEST_PATH.exists():
        previous = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        PREVIOUS_SNAPSHOT_PATH.write_text(json.dumps(previous, indent=2), encoding="utf-8")
        print(f"Saved the current manifest as the 'previous run' snapshot ({len(previous)} links).")
    else:
        previous = []
        print("No existing manifest found -- treating this as the first-ever run (nothing to diff against).")

    print(f"Re-scraping {source_url} ...")
    current = scrape_now(source_url)
    MANIFEST_PATH.write_text(json.dumps(current, indent=2), encoding="utf-8")
    print(f"Fetched {len(current)} link(s) this run.")

    diff = diff_manifests(previous, current)
    print("\n--- Change Detection Result ---")
    print(f"NEW ({len(diff['added'])}):" if diff["added"] else "NEW: none")
    for f in diff["added"]:
        print(f"  + {f}")

    print(f"REMOVED ({len(diff['removed'])}):" if diff["removed"] else "REMOVED: none")
    for f in diff["removed"]:
        print(f"  - {f}")

    print(
        f"POSTED DATE CHANGED ({len(diff['changed_dates'])}) -- worth re-downloading/"
        "re-hashing (Task 4) to confirm a real content change:"
        if diff["changed_dates"]
        else "POSTED DATE CHANGED: none"
    )
    for f in diff["changed_dates"]:
        print(f"  ~ {f}")

    if not diff["added"] and not diff["removed"] and not diff["changed_dates"]:
        print("\nNo changes detected since the last run.")

    print(
        "\nIn production, this same diff would run automatically: an Amazon "
        "EventBridge scheduled rule (e.g. daily at 6 AM) triggers this scrape "
        "as an AWS Lambda function; the Lambda compares the new file list "
        "against the previous run's manifest (stored in S3/DynamoDB instead "
        "of a local JSON file), and for anything added or changed, downloads "
        "it and runs it through the same Phase B pipeline, then posts a "
        "Claude-written change summary (docs/4_PROMPT_SPEC.md section 3) to "
        "wherever analysts should see it (chat, email, Slack -- channel TBD)."
    )


if __name__ == "__main__":
    main()
