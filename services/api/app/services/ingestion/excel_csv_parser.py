"""Excel and CSV ingestion with flexible header detection."""

from dataclasses import dataclass
import csv
import io
import re
from typing import Any

import pandas as pd


class FileParseError(Exception):
    """Raised when a spreadsheet or CSV cannot be parsed into tabular rows."""


@dataclass
class ParsedTable:
    available_sheets: list[str]
    selected_sheet: str
    columns: list[str]
    rows: list[dict[str, Any]]
    extraction_notes: list[str]


def _normalize_cell(value: Any) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = str(value).strip()
    return "" if text.lower() == "nan" else text


def _deduplicate_headers(raw_headers: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    headers: list[str] = []
    for idx, col in enumerate(raw_headers):
        base = col.strip() or f"column_{idx + 1}"
        count = seen.get(base, 0) + 1
        seen[base] = count
        headers.append(base if count == 1 else f"{base}_{count}")
    return headers


def _detect_header_row(raw_df: pd.DataFrame) -> int:
    """Locate the most likely header row among the top 15 rows."""
    keywords = re.compile(
        r"(date|amount|debit|credit|inflow|outflow|revenue|expense|desc|memo|narration|category|balance|total|type)",
        re.IGNORECASE,
    )
    best_idx = 0
    best_score = -1.0
    scan_limit = min(len(raw_df), 15)

    for idx in range(scan_limit):
        cells = [_normalize_cell(v) for v in raw_df.iloc[idx].tolist()]
        non_empty = [c for c in cells if c]
        if len(non_empty) < 2:
            continue
        text_cells = sum(1 for c in non_empty if re.search(r"[A-Za-z]", c))
        keyword_hits = sum(1 for c in non_empty if keywords.search(c))
        score = len(non_empty) * 1.0 + text_cells * 1.5 + keyword_hits * 3.0
        if score > best_score:
            best_score = score
            best_idx = idx
    return best_idx


def _dataframe_to_rows(raw_df: pd.DataFrame) -> tuple[list[str], list[dict[str, Any]]]:
    cleaned = raw_df.dropna(how="all").dropna(axis=1, how="all")
    if cleaned.empty:
        raise FileParseError("The selected sheet does not contain any tabular rows.")

    cleaned = cleaned.reset_index(drop=True)
    header_idx = _detect_header_row(cleaned)
    raw_headers = [_normalize_cell(v) for v in cleaned.iloc[header_idx].tolist()]
    columns = _deduplicate_headers(raw_headers)

    data_df = cleaned.iloc[header_idx + 1 :].reset_index(drop=True)
    rows: list[dict[str, Any]] = []
    for _, row in data_df.iterrows():
        values = [None if pd.isna(v) else v for v in row.tolist()]
        record = {
            columns[i]: values[i] if i < len(values) else None
            for i in range(len(columns))
        }
        if any(_normalize_cell(v) != "" for v in record.values()):
            rows.append(record)

    if not rows:
        raise FileParseError(
            "Headers were detected, but no transaction or summary rows followed them."
        )
    return columns, rows


def _decode_csv_text(content: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise FileParseError("Could not decode CSV text as UTF-8 or Latin-1.")


def _detect_csv_delimiter(text: str) -> str:
    lines = [line for line in text.splitlines()[:25] if line.strip()]
    best_delim = ","
    best_score = -1.0
    for delim in (",", ";", "\t", "|"):
        counts = [len(next(csv.reader([line], delimiter=delim))) for line in lines]
        multi = [c for c in counts if c > 1]
        if not multi:
            continue
        consistency = multi.count(max(set(multi), key=multi.count)) / len(multi)
        score = len(multi) * 2.0 + consistency * 5.0 + max(multi) * 0.1
        if score > best_score:
            best_score = score
            best_delim = delim
    return best_delim


def parse_csv_bytes(content: bytes) -> ParsedTable:
    text = _decode_csv_text(content)
    if not text.strip():
        raise FileParseError("The uploaded CSV file is empty.")

    delimiter = _detect_csv_delimiter(text)
    try:
        parsed_rows = [
            row
            for row in csv.reader(io.StringIO(text), delimiter=delimiter)
            if any(cell.strip() for cell in row)
        ]
    except Exception as exc:
        raise FileParseError(f"Could not parse CSV structure: {exc}") from exc

    if not parsed_rows:
        raise FileParseError("The uploaded CSV file contains no rows.")

    max_cols = max(len(r) for r in parsed_rows)
    padded = [r + [""] * (max_cols - len(r)) for r in parsed_rows]
    raw_df = pd.DataFrame(padded)

    columns, rows = _dataframe_to_rows(raw_df)
    return ParsedTable(
        available_sheets=["CSV"],
        selected_sheet="CSV",
        columns=columns,
        rows=rows,
        extraction_notes=[],
    )


def parse_excel_bytes(
    content: bytes,
    file_format: str,
    selected_sheet: str | None = None,
) -> ParsedTable:
    engine = "openpyxl" if file_format == "xlsx" else "xlrd"
    try:
        excel_file = pd.ExcelFile(io.BytesIO(content), engine=engine)
    except Exception as exc:
        raise FileParseError(
            f"Could not open {file_format.upper()} workbook: {exc}"
        ) from exc

    sheets = [str(name) for name in excel_file.sheet_names]
    if not sheets:
        raise FileParseError("The uploaded workbook contains no sheets.")

    target_sheet = selected_sheet if selected_sheet in sheets else sheets[0]
    try:
        raw_df = pd.read_excel(
            excel_file,
            sheet_name=target_sheet,
            header=None,
            dtype=object,
        )
    except Exception as exc:
        raise FileParseError(
            f"Could not read sheet '{target_sheet}': {exc}"
        ) from exc

    columns, rows = _dataframe_to_rows(raw_df)
    notes: list[str] = []
    if len(sheets) > 1:
        notes.append(
            f"Workbook has {len(sheets)} sheets ({', '.join(sheets)}). Currently reading '{target_sheet}'."
        )
    return ParsedTable(
        available_sheets=sheets,
        selected_sheet=target_sheet,
        columns=columns,
        rows=rows,
        extraction_notes=notes,
    )
