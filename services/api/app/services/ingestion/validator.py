"""Data-quality validation, date/amount normalization, and preview generation."""

from datetime import date, datetime
import re
from typing import Any, Literal

import pandas as pd

from app.schemas.upload import ColumnMapping, DataQualityReport, PreviewRow

_ISO_DATE_RE = re.compile(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})$")
_ISO_MONTH_RE = re.compile(r"^(\d{4})[-/](\d{1,2})$")
_SLASH_OR_DASH_DATE_RE = re.compile(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})$")
_INCOME_WORDS = re.compile(
    r"\b(income|credit|cr|inflow|revenue|sale|sales|deposit|receipt)\b", re.IGNORECASE
)
_EXPENSE_WORDS = re.compile(
    r"\b(expense|debit|dr|outflow|cost|withdrawal|payment|spend|purchase)\b",
    re.IGNORECASE,
)


def _is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and pd.isna(value):
        return True
    return str(value).strip() in ("", "nan", "NaN", "None", "NULL", "null", "-")


def parse_flexible_date(value: Any) -> tuple[date | None, str | None]:
    """Parse common spreadsheet/statement dates and return (date, style_label)."""
    if _is_empty(value):
        return None, None

    if isinstance(value, pd.Timestamp):
        return value.date(), "Timestamp"
    if isinstance(value, datetime):
        return value.date(), "Timestamp"
    if isinstance(value, date):
        return value, "Date"

    raw = str(value).strip()
    # Strip trailing time portion like "2025-04-01 00:00:00"
    if " " in raw and re.match(r"^\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2}", raw):
        raw = raw.split(" ", 1)[0]
    elif "T" in raw and re.match(r"^\d{4}-\d{2}-\d{2}T", raw):
        raw = raw.split("T", 1)[0]

    iso_match = _ISO_DATE_RE.match(raw)
    if iso_match:
        try:
            y, m, d = map(int, iso_match.groups())
            return date(y, m, d), "YYYY-MM-DD"
        except ValueError:
            return None, None

    month_match = _ISO_MONTH_RE.match(raw)
    if month_match:
        try:
            y, m = map(int, month_match.groups())
            return date(y, m, 1), "YYYY-MM"
        except ValueError:
            return None, None

    slash_match = _SLASH_OR_DASH_DATE_RE.match(raw)
    if slash_match:
        first, second, year_part = map(int, slash_match.groups())
        if year_part < 100:
            year_part += 2000 if year_part < 70 else 1900
        if first > 12 and second <= 12:
            try:
                return date(year_part, second, first), "DD/MM/YYYY"
            except ValueError:
                return None, None
        if second > 12 and first <= 12:
            try:
                return date(year_part, first, second), "MM/DD/YYYY"
            except ValueError:
                return None, None
        # Ambiguous (both <= 12): default to day-first
        try:
            return date(year_part, second, first), "DMY/MDY-ambiguous"
        except ValueError:
            return None, None

    for fmt, style in (
        ("%d %b %Y", "DD MMM YYYY"),
        ("%d-%b-%Y", "DD-MMM-YYYY"),
        ("%d %B %Y", "DD Month YYYY"),
        ("%b %Y", "MMM YYYY"),
        ("%B %Y", "Month YYYY"),
        ("%Y-%b", "YYYY-MMM"),
    ):
        try:
            return datetime.strptime(raw, fmt).date(), style
        except ValueError:
            continue

    return None, None


def parse_flexible_amount(value: Any) -> tuple[float | None, Literal["cr", "dr", None]]:
    """Parse numeric amounts with currency symbols, commas, parentheses, or Cr/Dr."""
    if _is_empty(value):
        return None, None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if pd.isna(value):
            return None, None
        return float(value), None

    raw = str(value).strip()
    suffix_hint: Literal["cr", "dr", None] = None
    if re.search(r"\bCR\b\.?$", raw, re.IGNORECASE):
        suffix_hint = "cr"
        raw = re.sub(r"\bCR\b\.?$", "", raw, flags=re.IGNORECASE).strip()
    elif re.search(r"\bDR\b\.?$", raw, re.IGNORECASE):
        suffix_hint = "dr"
        raw = re.sub(r"\bDR\b\.?$", "", raw, flags=re.IGNORECASE).strip()

    negative_parens = raw.startswith("(") and raw.endswith(")")
    if negative_parens:
        raw = raw[1:-1].strip()

    cleaned = re.sub(r"[₹$€£,\s]", "", raw)
    if not cleaned:
        return None, suffix_hint

    try:
        parsed = float(cleaned)
    except ValueError:
        return None, suffix_hint

    if negative_parens:
        parsed = -abs(parsed)
    return parsed, suffix_hint


def _resolve_amount_and_flow(
    row: dict[str, Any], mapping: ColumnMapping
) -> tuple[float | None, Literal["income", "expense", "unknown"], list[str]]:
    issues: list[str] = []
    type_raw = str(row.get(mapping.type, "")).strip() if mapping.type else ""

    if mapping.inflow or mapping.outflow:
        inflow_val: float | None = None
        outflow_val: float | None = None
        if mapping.inflow and not _is_empty(row.get(mapping.inflow)):
            inflow_val, _ = parse_flexible_amount(row.get(mapping.inflow))
            if inflow_val is None:
                issues.append(f"Invalid inflow amount '{row.get(mapping.inflow)}'")
        if mapping.outflow and not _is_empty(row.get(mapping.outflow)):
            outflow_val, _ = parse_flexible_amount(row.get(mapping.outflow))
            if outflow_val is None:
                issues.append(f"Invalid outflow amount '{row.get(mapping.outflow)}'")

        if inflow_val is not None and inflow_val != 0 and (outflow_val is None or outflow_val == 0):
            return abs(inflow_val), "income", issues
        if outflow_val is not None and outflow_val != 0 and (inflow_val is None or inflow_val == 0):
            return -abs(outflow_val), "expense", issues
        if inflow_val is not None and outflow_val is not None:
            net = abs(inflow_val) - abs(outflow_val)
            flow: Literal["income", "expense", "unknown"] = (
                "income" if net >= 0 else "expense"
            )
            return net, flow, issues
        if not issues:
            issues.append("Missing inflow/outflow amount")
        return None, "unknown", issues

    if mapping.amount:
        raw_amt = row.get(mapping.amount)
        if _is_empty(raw_amt):
            issues.append("Missing amount")
            return None, "unknown", issues
        parsed, suffix_hint = parse_flexible_amount(raw_amt)
        if parsed is None:
            issues.append(f"Invalid amount '{raw_amt}'")
            return None, "unknown", issues

        if suffix_hint == "dr" or (type_raw and _EXPENSE_WORDS.search(type_raw)):
            return -abs(parsed), "expense", issues
        if suffix_hint == "cr" or (type_raw and _INCOME_WORDS.search(type_raw)):
            return abs(parsed), "income", issues
        if parsed < 0:
            return parsed, "expense", issues
        return parsed, "income", issues

    issues.append("No amount or inflow/outflow column mapped")
    return None, "unknown", issues


def validate_and_preview(
    rows: list[dict[str, Any]],
    mapping: ColumnMapping,
    *,
    preview_limit: int = 25,
) -> tuple[DataQualityReport, list[PreviewRow]]:
    """Validate rows against column mapping and build a data-quality summary."""
    total_rows = len(rows)
    has_amount_mapping = bool(mapping.amount or mapping.inflow or mapping.outflow)
    has_required_mapping = bool(mapping.date and has_amount_mapping)

    missing_value_count = 0
    invalid_date_count = 0
    invalid_amount_count = 0
    duplicate_row_count = 0
    valid_rows = 0

    date_styles: set[str] = set()
    parsed_dates: list[date] = []
    seen_signatures: set[tuple[str, float, str, str]] = set()
    preview_rows: list[PreviewRow] = []

    for idx, row in enumerate(rows, start=1):
        row_issues: list[str] = []

        norm_date: date | None = None
        if mapping.date:
            raw_date = row.get(mapping.date)
            if _is_empty(raw_date):
                missing_value_count += 1
                invalid_date_count += 1
                row_issues.append("Missing date")
            else:
                norm_date, style = parse_flexible_date(raw_date)
                if norm_date is None:
                    invalid_date_count += 1
                    row_issues.append(f"Invalid date '{raw_date}'")
                else:
                    parsed_dates.append(norm_date)
                    if style and style != "DMY/MDY-ambiguous":
                        date_styles.add(style)
        else:
            row_issues.append("Date column not mapped")

        norm_amount: float | None = None
        flow_type: Literal["income", "expense", "unknown"] = "unknown"
        if has_amount_mapping:
            norm_amount, flow_type, amt_issues = _resolve_amount_and_flow(row, mapping)
            if amt_issues:
                row_issues.extend(amt_issues)
                if any(msg.startswith("Missing") for msg in amt_issues):
                    missing_value_count += 1
                else:
                    invalid_amount_count += 1
        else:
            row_issues.append("Amount column not mapped")

        balance_val: float | None = None
        if mapping.balance and not _is_empty(row.get(mapping.balance)):
            parsed_bal, _ = parse_flexible_amount(row.get(mapping.balance))
            if parsed_bal is None:
                row_issues.append(f"Invalid balance '{row.get(mapping.balance)}'")
            else:
                balance_val = parsed_bal

        category_val = (
            str(row.get(mapping.category)).strip()
            if mapping.category and not _is_empty(row.get(mapping.category))
            else None
        )
        desc_val = (
            str(row.get(mapping.description)).strip()
            if mapping.description and not _is_empty(row.get(mapping.description))
            else None
        )

        if norm_date is not None and norm_amount is not None:
            sig = (
                norm_date.isoformat(),
                round(norm_amount, 2),
                (category_val or "").lower(),
                (desc_val or "").lower(),
            )
            if sig in seen_signatures:
                duplicate_row_count += 1
                row_issues.append("Possible duplicate transaction")
            else:
                seen_signatures.add(sig)
                valid_rows += 1

        if len(preview_rows) < preview_limit:
            safe_raw = {
                k: (None if _is_empty(v) else str(v).strip())
                for k, v in row.items()
            }
            preview_rows.append(
                PreviewRow(
                    row_number=idx,
                    raw=safe_raw,
                    normalized_date=norm_date.isoformat() if norm_date else None,
                    normalized_amount=round(norm_amount, 2) if norm_amount is not None else None,
                    flow_type=flow_type,
                    category=category_val,
                    description=desc_val,
                    balance=round(balance_val, 2) if balance_val is not None else None,
                    issues=row_issues,
                )
            )

    inconsistent_dates = len(date_styles) > 1
    date_start = min(parsed_dates).isoformat() if parsed_dates else None
    date_end = max(parsed_dates).isoformat() if parsed_dates else None
    months_covered = 0
    exceeds_30_months = False
    if parsed_dates:
        min_d, max_d = min(parsed_dates), max(parsed_dates)
        months_covered = (max_d.year - min_d.year) * 12 + (max_d.month - min_d.month) + 1
        exceeds_30_months = months_covered > 30

    warnings: list[str] = []
    if not has_required_mapping:
        warnings.append(
            "Map both a Date column and an Amount (or Inflow/Outflow) column to enable processing."
        )
    if inconsistent_dates:
        warnings.append(
            f"Multiple date styles detected ({', '.join(sorted(date_styles))}). Verify day/month order in the preview."
        )
    if invalid_date_count > 0:
        warnings.append(f"{invalid_date_count} row(s) have missing or unrecognized dates.")
    if invalid_amount_count > 0:
        warnings.append(f"{invalid_amount_count} row(s) have invalid monetary amounts.")
    if duplicate_row_count > 0:
        warnings.append(
            f"{duplicate_row_count} potential duplicate transaction(s) detected."
        )
    if exceeds_30_months:
        warnings.append(
            f"Uploaded records span {months_covered} months; Foresight supports up to 30 months of historical data."
        )

    can_confirm = has_required_mapping and valid_rows > 0 and not exceeds_30_months

    report = DataQualityReport(
        total_rows=total_rows,
        valid_rows=valid_rows,
        missing_value_count=missing_value_count,
        invalid_date_count=invalid_date_count,
        invalid_amount_count=invalid_amount_count,
        duplicate_row_count=duplicate_row_count,
        inconsistent_date_formats=inconsistent_dates,
        detected_date_styles=sorted(date_styles),
        date_range_start=date_start,
        date_range_end=date_end,
        months_covered=months_covered,
        exceeds_30_months=exceeds_30_months,
        warnings=warnings,
        can_confirm=can_confirm,
    )
    return report, preview_rows
