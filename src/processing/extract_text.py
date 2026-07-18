"""
Phase B, Tasks 5 & 6 (docs/6_TASKS.md): extract text from every supported
Document Record type into a common structured form -- a list of citable
units (page/slide/paragraph/row + its text) -- ready for Task 9 to chunk.

PDF pages with no extractable text layer (scanned/image pages) fall back to
Amazon Textract OCR (docs/5_ARCHITECTURE.md — not Rekognition): the page is
rasterized to a PNG and sent to Textract's synchronous DetectDocumentText,
one page/image at a time, since the synchronous API doesn't take arbitrary
multi-page PDFs.

Note: none of the current real documents have scanned/image pages (checked
during initial review — both sample PDFs had native text layers), so the
OCR branch below is implemented per Task 5's spec but not yet exercised
against a real scanned page. Flag if/when one shows up on a re-scrape.

DOCX has no natural pagination, so this treats each paragraph as the
citable sub-unit (Task 9 groups a range of them into one chunk, analogous
to XLSX's row_range) -- `citation_unit_type: paragraph_range` isn't yet in
docs/3_DATA_MODEL.md's enum and should be added there.

XLSX/CSV (Task 6): no real file of either type exists among the current 44
active documents -- the live page only ever served pdf/docx/zip/m4a, so
this is implemented per Task 6's spec and exercised only against a small
synthetic workbook/CSV, not a real sample. Revisit if one shows up on a
re-scrape.
"""
from __future__ import annotations

import csv
import io
import json
import sys
from pathlib import Path

import docx
import fitz  # PyMuPDF
import openpyxl
from pptx import Presentation

from src.aws_config import client as aws_client
from src.aws_config import load_env, require, s3_client
from src.processing.fetch_bytes import get_document_bytes

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RECORDS_PATH = PROJECT_ROOT / "data" / "document_records.json"
EXTRACTED_DIR = PROJECT_ROOT / "data" / "extracted"
OCR_RENDER_DPI = 200


def extract_pdf(data: bytes, textract_client) -> list[dict]:
    units = []
    with fitz.open(stream=data, filetype="pdf") as pdf:
        for index, page in enumerate(pdf):
            page_number = index + 1
            text = page.get_text("text").strip()
            ocr_used = False
            if not text:
                pixmap = page.get_pixmap(dpi=OCR_RENDER_DPI)
                image_bytes = pixmap.tobytes("png")
                response = textract_client.detect_document_text(
                    Document={"Bytes": image_bytes}
                )
                lines = [
                    block["Text"]
                    for block in response.get("Blocks", [])
                    if block["BlockType"] == "LINE"
                ]
                text = "\n".join(lines)
                ocr_used = True
            if not text:
                continue
            unit = {"unit_type": "page", "unit_value": str(page_number), "text": text}
            if ocr_used:
                unit["ocr"] = True
            units.append(unit)
    return units


def extract_docx(data: bytes) -> list[dict]:
    document = docx.Document(io.BytesIO(data))
    units = []
    for index, paragraph in enumerate(document.paragraphs):
        text = paragraph.text.strip()
        if not text:
            continue
        units.append({"unit_type": "paragraph", "unit_value": str(index + 1), "text": text})
    return units


def extract_pptx(data: bytes) -> list[dict]:
    presentation = Presentation(io.BytesIO(data))
    units = []
    for index, slide in enumerate(presentation.slides):
        texts = [
            shape.text_frame.text.strip()
            for shape in slide.shapes
            if shape.has_text_frame and shape.text_frame.text.strip()
        ]
        text = "\n".join(texts)
        if text:
            units.append({"unit_type": "slide", "unit_value": str(index + 1), "text": text})
    return units


def _format_row(headers: list[str], row: list) -> str | None:
    """Row -> readable 'Field: Value' text (per line), not a raw cell dump."""
    lines = []
    for header, value in zip(headers, row):
        if value is None or str(value).strip() == "":
            continue
        header_label = str(header).strip() if header else "Value"
        lines.append(f"{header_label}: {value}")
    return "\n".join(lines) if lines else None


def extract_csv(data: bytes) -> list[dict]:
    text = data.decode("utf-8-sig", errors="replace")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return []
    headers, *data_rows = rows
    units = []
    for row_index, row in enumerate(data_rows, start=1):
        formatted = _format_row(headers, row)
        if formatted:
            units.append({"unit_type": "row", "unit_value": str(row_index), "text": formatted})
    return units


def extract_xlsx(data: bytes) -> list[dict]:
    workbook = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    units = []
    for sheet in workbook.worksheets:
        rows = sheet.iter_rows(values_only=True)
        try:
            headers = list(next(rows))
        except StopIteration:
            continue
        for row_index, row in enumerate(rows, start=2):  # row 1 was the header
            formatted = _format_row(headers, list(row))
            if formatted:
                units.append(
                    {
                        "unit_type": "row",
                        "unit_value": str(row_index),
                        "text": formatted,
                        "sheet": sheet.title,
                    }
                )
    return units


EXTRACTORS = {
    "pdf": extract_pdf,
    "docx": extract_docx,
    "pptx": extract_pptx,
    "csv": extract_csv,
    "xlsx": extract_xlsx,
}


def main() -> None:
    if not RECORDS_PATH.exists():
        print(f"{RECORDS_PATH} not found — run Tasks 3/4/7 first.", file=sys.stderr)
        sys.exit(1)

    config = load_env()
    bucket_name = require(config, "S3_RAW_BUCKET_NAME")
    client = s3_client(config)
    textract_client = aws_client("textract", config)

    records = json.loads(RECORDS_PATH.read_text(encoding="utf-8"))
    EXTRACTED_DIR.mkdir(parents=True, exist_ok=True)

    extracted_count = 0
    skipped_types: dict[str, int] = {}
    for record in records:
        if record["status"] != "active":
            continue

        output_path = EXTRACTED_DIR / f"{record['document_id']}.json"
        if output_path.exists():
            continue

        extractor = EXTRACTORS.get(record["file_type"])
        if extractor is None:
            skipped_types[record["file_type"]] = skipped_types.get(record["file_type"], 0) + 1
            continue

        data = get_document_bytes(client, bucket_name, record)
        units = extractor(data, textract_client) if record["file_type"] == "pdf" else extractor(data)

        output_path.write_text(
            json.dumps(
                {
                    "document_id": record["document_id"],
                    "filename": record["filename"],
                    "units": units,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        ocr_pages = sum(1 for u in units if u.get("ocr"))
        ocr_note = f" ({ocr_pages} OCR page(s))" if ocr_pages else ""
        print(f"extracted {record['document_id']}  {record['filename']}  [{len(units)} unit(s)]{ocr_note}")
        extracted_count += 1

    print(f"\n{extracted_count} document(s) newly extracted.")
    if skipped_types:
        print(f"Skipped (no extractor for this file_type yet): {skipped_types}")


if __name__ == "__main__":
    main()
