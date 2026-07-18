"""
Phase A, Task 1 (docs/6_TASKS.md): fetch the PECO Documents page and extract
every document link on it into a local manifest for inspection.

Deliberately scoped to fetch + extract only — no downloading, no S3 upload,
no Document Record persistence. That's Tasks 2-3.
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import requests
from bs4 import BeautifulSoup, NavigableString, Tag

from src.aws_config import load_env
from src.test_mode import filter_for_test_mode, is_test_mode

DEFAULT_SOURCE_URL = (
    "https://www.pecoprocurement.com/index.cfm?s=supplierInformation&p=documents"
)
USER_AGENT = "BETM-POC-DocBot/0.1 (+internal proof-of-concept; contact: BETM delivery team)"
REQUEST_TIMEOUT_SECONDS = 30

# The live page serves documents from this relative path prefix; matching on
# it (rather than a fixed extension allowlist) means new file types showing
# up on the page later — e.g. pptx/xlsx, per docs/2_DATA_FLOW.md's later
# processing steps — are still captured here without code changes.
DOCUMENT_PATH_MARKERS = ("assets/files/",)
# Fallback for links that don't match the marker above, so nothing plausible
# is silently dropped.
KNOWN_DOCUMENT_EXTENSIONS = {
    "pdf", "doc", "docx", "ppt", "pptx", "xls", "xlsx", "csv",
    "zip", "mp3", "m4a", "wav", "wma", "wmv", "mp4",
}
NON_DOCUMENT_HREF_PREFIXES = ("mailto:", "javascript:", "tel:", "#")

MONTH_NAMES = (
    "January|February|March|April|May|June|July|August|September|"
    "October|November|December"
)
HEADING_RE = re.compile(rf"-\s*(?:{MONTH_NAMES})\s+20\d{{2}}", re.IGNORECASE)
DATE_RE = re.compile(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b")


@dataclass
class DocumentLink:
    filename: str
    source_url: str
    section: str | None
    date_posted: str | None
    link_text: str


def fetch_page_html(url: str) -> str:
    response = requests.get(
        url, headers={"User-Agent": USER_AGENT}, timeout=REQUEST_TIMEOUT_SECONDS
    )
    response.raise_for_status()
    return response.text


def is_document_href(href: str) -> bool:
    if not href:
        return False
    href_lower = href.strip().lower()
    if href_lower.startswith(NON_DOCUMENT_HREF_PREFIXES):
        return False
    if "index.cfm" in href_lower:
        return False
    if any(marker in href_lower for marker in DOCUMENT_PATH_MARKERS):
        return True
    last_segment = href_lower.rsplit("/", 1)[-1]
    ext = last_segment.rsplit(".", 1)[-1] if "." in last_segment else ""
    return ext in KNOWN_DOCUMENT_EXTENSIONS


def own_text(li: Tag) -> str:
    """Text belonging directly to this <li>, excluding any nested <ul>/<ol>."""
    parts = []
    for child in li.children:
        if isinstance(child, NavigableString):
            parts.append(str(child))
        elif isinstance(child, Tag):
            if child.name in ("ul", "ol"):
                continue
            parts.append(child.get_text())
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def extract_date_posted(text: str) -> str | None:
    match = DATE_RE.search(text)
    if not match:
        return None
    month, day, year = (int(part) for part in match.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def filename_from_url(url: str) -> str:
    path = urlparse(url).path
    return unquote(path.rsplit("/", 1)[-1])


def extract_document_links(html: str, page_url: str) -> list[DocumentLink]:
    soup = BeautifulSoup(html, "lxml")
    links: list[DocumentLink] = []
    current_section: str | None = None

    for li in soup.find_all("li"):
        # Only anchors whose *nearest* enclosing <li> is this one — avoids
        # re-processing the same <a> once per ancestor <li> in nested lists.
        anchors = [a for a in li.find_all("a") if a.find_parent("li") is li]
        text = own_text(li)

        if not anchors:
            if text and HEADING_RE.search(text):
                current_section = text
            continue

        date_posted = extract_date_posted(text)
        for anchor in anchors:
            href = anchor.get("href", "")
            if not is_document_href(href):
                continue
            absolute_url = urljoin(page_url, href)
            link_text = text or filename_from_url(absolute_url)
            links.append(
                DocumentLink(
                    filename=filename_from_url(absolute_url),
                    source_url=absolute_url,
                    section=current_section,
                    date_posted=date_posted,
                    link_text=link_text,
                )
            )

    return links


def main() -> None:
    config = load_env()
    source_url = config.get("SOURCE_DOCUMENTS_URL") or DEFAULT_SOURCE_URL
    output_path = Path(__file__).resolve().parents[2] / "data" / "raw_link_manifest.json"

    print(f"Fetching: {source_url}")
    html = fetch_page_html(source_url)
    links = extract_document_links(html, source_url)

    if not links:
        print("No document links found — page structure may have changed.", file=sys.stderr)
        sys.exit(1)

    link_dicts = [asdict(link) for link in links]
    if is_test_mode(config):
        link_dicts = filter_for_test_mode(link_dicts)
        print(f"TEST_MODE on — capped to {len(link_dicts)} document(s).")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(link_dicts, indent=2), encoding="utf-8")
    links = [DocumentLink(**d) for d in link_dicts]

    sections: dict[str | None, int] = {}
    for link in links:
        sections[link.section] = sections.get(link.section, 0) + 1

    print(f"Extracted {len(links)} document link(s) across {len(sections)} section(s):")
    for section, count in sections.items():
        print(f"  - {section!r}: {count}")
    print(f"Manifest written to: {output_path}")


if __name__ == "__main__":
    main()
