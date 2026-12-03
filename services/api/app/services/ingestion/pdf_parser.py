"""PDF financial table extraction with optional Tesseract OCR fallback."""

import io
import re
import shutil
from typing import Any

import pdfplumber

from app.services.ingestion.excel_csv_parser import (
    FileParseError,
    ParsedTable,
    _deduplicate_headers,
)

_DATE_LINE_RE = re.compile(
    r"^\s*(\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4})\s+(.+?)\s+([+-]?(?:₹|\$|€|£)?\s*\(?[\d,]+(?:\.\d{1,2})?\)?(?:\s*(?:CR|DR))?)\s*$",
    re.IGNORECASE,
)


def _rows_from_table_grid(tables: list[list[list[str | None]]]) -> tuple[list[str], list[dict[str, Any]]]:
    all_rows: list[list[str]] = []
    for table in tables:
        for row in table:
            cleaned = [str(cell).replace("\n", " ").strip() if cell is not None else "" for cell in row]
            if any(cleaned):
                all_rows.append(cleaned)

    if len(all_rows) < 2:
        return [], []

    header = _deduplicate_headers(all_rows[0])
    width = len(header)
    records: list[dict[str, Any]] = []
    for row in all_rows[1:]:
        if row == all_rows[0]:
            # Skip repeated page headers
            continue
        padded = row + [""] * max(0, width - len(row))
        record = {header[i]: padded[i] for i in range(width)}
        if any(str(v).strip() for v in record.values()):
            records.append(record)
    return header, records


def _rows_from_ledger_lines(text: str) -> tuple[list[str], list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    for line in text.splitlines():
        match = _DATE_LINE_RE.match(line)
        if match:
            records.append(
                {
                    "Date": match.group(1).strip(),
                    "Description": match.group(2).strip(),
                    "Amount": match.group(3).strip(),
                }
            )
    if not records:
        return [], []
    return ["Date", "Description", "Amount"], records


def _ocr_pdf_text(content: bytes) -> tuple[str, bool]:
    """Run OCR on rendered PDF pages if Tesseract binary is installed."""
    if shutil.which("tesseract") is None:
        return "", False

    import pypdfium2 as pdfium
    import pytesseract

    doc = pdfium.PdfDocument(content)
    chunks: list[str] = []
    try:
        for page_idx in range(min(len(doc), 25)):
            page = doc[page_idx]
            bitmap = page.render(scale=2.0)
            pil_image = bitmap.to_pil()
            chunks.append(pytesseract.image_to_string(pil_image))
    finally:
        doc.close()
    return "\n".join(chunks), True


def parse_pdf_bytes(content: bytes) -> ParsedTable:
    if not content:
        raise FileParseError("The uploaded PDF file is empty.")

    tables: list[list[list[str | None]]] = []
    extracted_text_parts: list[str] = []

    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            if len(pdf.pages) == 0:
                raise FileParseError("The uploaded PDF contains no pages.")
            for page in pdf.pages:
                page_tables = page.extract_tables() or []
                tables.extend(page_tables)
                page_text = page.extract_text() or ""
                if page_text.strip():
                    extracted_text_parts.append(page_text)
    except FileParseError:
        raise
    except Exception as exc:
        raise FileParseError(f"Could not read PDF file: {exc}") from exc

    if tables:
        columns, rows = _rows_from_table_grid(tables)
        if rows:
            return ParsedTable(
                available_sheets=["PDF Tables"],
                selected_sheet="PDF Tables",
                columns=columns,
                rows=rows,
                extraction_notes=["Extracted structured tables from PDF pages."],
            )

    full_text = "\n".join(extracted_text_parts)
    if full_text.strip():
        columns, rows = _rows_from_ledger_lines(full_text)
        if rows:
            return ParsedTable(
                available_sheets=["PDF Ledger"],
                selected_sheet="PDF Ledger",
                columns=columns,
                rows=rows,
                extraction_notes=[
                    "No bordered table grids found; extracted date-description-amount lines from PDF text."
                ],
            )
        raise FileParseError(
            "Text was found in the PDF, but no financial table or date/amount ledger rows could be identified. "
            "Export the statement as CSV or Excel if possible."
        )

    # Scanned image PDF: attempt OCR if Tesseract is available
    ocr_text, ocr_available = _ocr_pdf_text(content)
    if not ocr_available:
        raise FileParseError(
            "This PDF appears to be a scanned image without selectable text, and OCR (Tesseract) is not available "
            "in this environment. Please upload a digital PDF, CSV, or Excel file."
        )

    columns, rows = _rows_from_ledger_lines(ocr_text)
    if rows:
        return ParsedTable(
            available_sheets=["PDF OCR"],
            selected_sheet="PDF OCR",
            columns=columns,
            rows=rows,
            extraction_notes=[
                "Document had no embedded text; rows were extracted via OCR. Verify amounts and dates carefully before confirming."
            ],
        )

    raise FileParseError(
        "OCR ran on the scanned PDF, but no structured date-and-amount financial rows could be reliably extracted. "
        "Foresight will not guess missing figures; please upload a clearer statement or CSV/Excel export."
    )
