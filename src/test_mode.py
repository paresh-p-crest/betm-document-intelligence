"""
TEST_MODE support (see .env.example) -- for fast UI iteration, cap a freshly
scraped manifest down to a small, hand-picked, mixed-type subset before
anything gets downloaded, so the whole pipeline finishes in a couple of
minutes instead of the ~20+ minutes the full corpus takes (dominated by the
23.7MB webcast audio download + its Amazon Transcribe job).

`.m4a`/audio files are deliberately excluded from the test set -- that's
what makes "runs quickly" true. transcribe_audio.py already no-ops cleanly
when there's nothing transcribable, so no other script needs to change.
"""
from __future__ import annotations

TEST_MODE_DOC_COUNT = 5
AUDIO_EXTENSIONS = {"mp3", "m4a", "wav", "wma", "wmv", "mp4"}


def is_test_mode(config: dict[str, str | None]) -> bool:
    """Takes the dict from aws_config.load_env(), like every other config
    read in this project -- never the ambient process environment, so a
    value only set in .env is never silently missed (see aws_config.py's
    module docstring for why)."""
    return (config.get("TEST_MODE") or "").strip().lower() in ("1", "true", "yes")


def filter_for_test_mode(links: list[dict]) -> list[dict]:
    """Pick a small, type-diverse, non-audio subset for fast iteration.

    Priority: one PDF, one DOCX, one ZIP first (so every major processing
    branch -- text extraction, zip expansion -- still gets exercised), then
    fill up to TEST_MODE_DOC_COUNT with whatever non-audio documents remain.
    """
    non_audio = [
        link for link in links
        if link["filename"].rsplit(".", 1)[-1].lower() not in AUDIO_EXTENSIONS
    ]

    picked: list[dict] = []
    picked_filenames: set[str] = set()

    def take_first(extension: str) -> None:
        for link in non_audio:
            if link["filename"].lower().endswith(f".{extension}") and link["filename"] not in picked_filenames:
                picked.append(link)
                picked_filenames.add(link["filename"])
                return

    for extension in ("pdf", "docx", "zip"):
        take_first(extension)

    for link in non_audio:
        if len(picked) >= TEST_MODE_DOC_COUNT:
            break
        if link["filename"] not in picked_filenames:
            picked.append(link)
            picked_filenames.add(link["filename"])

    return picked[:TEST_MODE_DOC_COUNT]
