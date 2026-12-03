"""Automatic column identification for varied business spreadsheet formats."""

import re
from typing import Any

from app.schemas.upload import ColumnMapping

_DATE_PATTERNS = [
    r"\b(transaction\s*)?date\b",
    r"\bposted\b",
    r"\bvalue\s*date\b",
    r"\bmonth\b",
    r"\bperiod\b",
    r"\bday\b",
]
_INFLOW_PATTERNS = [
    r"\bcredit\b",
    r"\binflow\b",
    r"\bdeposit\b",
    r"\breceipt\b",
    r"\brevenue\b",
    r"\bsales\b",
    r"\bincome\b",
    r"\bmoney\s*in\b",
]
_OUTFLOW_PATTERNS = [
    r"\bdebit\b",
    r"\boutflow\b",
    r"\bwithdrawal\b",
    r"\bpayment\b",
    r"\bexpense\b",
    r"\bcost\b",
    r"\bspend\b",
    r"\bmoney\s*out\b",
]
_AMOUNT_PATTERNS = [
    r"\bnet\s*amount\b",
    r"\bamount\b",
    r"\bvalue\b",
    r"\btotal\b",
    r"\bsum\b",
    r"\bnet\b",
]
_TYPE_PATTERNS = [
    r"\b(transaction\s*)?type\b",
    r"\bdr\s*/?\s*cr\b",
    r"\bcr\s*/?\s*dr\b",
    r"\bdirection\b",
    r"\bflow\b",
    r"\bkind\b",
]
_CATEGORY_PATTERNS = [
    r"\bcategory\b",
    r"\baccount\b",
    r"\bhead\b",
    r"\bgroup\b",
    r"\btag\b",
]
_DESC_PATTERNS = [
    r"\bdescription\b",
    r"\bnarration\b",
    r"\bparticulars\b",
    r"\bmemo\b",
    r"\bdetails\b",
    r"\bmerchant\b",
    r"\bvendor\b",
    r"\bcustomer\b",
    r"\bnote\b",
]
_BALANCE_PATTERNS = [
    r"\b(closing\s*|running\s*|cash\s*)?balance\b",
    r"\bbal\b",
]


def _find_match(
    columns: list[str], patterns: list[str], excluded: set[str]
) -> str | None:
    for pattern in patterns:
        regex = re.compile(pattern, re.IGNORECASE)
        for col in columns:
            if col in excluded:
                continue
            if regex.search(col):
                return col
    return None


def _looks_like_date_column(col: str, rows: list[dict[str, Any]]) -> bool:
    sample = [str(r.get(col, "")).strip() for r in rows[:15] if r.get(col) not in (None, "")]
    if not sample:
        return False
    date_like = sum(
        1
        for val in sample
        if re.search(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4}", val)
    )
    return date_like >= max(1, len(sample) // 2)


def infer_column_mapping(
    columns: list[str], rows: list[dict[str, Any]]
) -> ColumnMapping:
    """Infer column roles from header names and fall back to sample content."""
    used: set[str] = set()

    date_col = _find_match(columns, _DATE_PATTERNS, used)
    if date_col is None:
        for col in columns:
            if _looks_like_date_column(col, rows):
                date_col = col
                break
    if date_col:
        used.add(date_col)

    inflow_col = _find_match(columns, _INFLOW_PATTERNS, used)
    if inflow_col:
        used.add(inflow_col)

    outflow_col = _find_match(columns, _OUTFLOW_PATTERNS, used)
    if outflow_col:
        used.add(outflow_col)

    amount_col = None
    if not (inflow_col and outflow_col):
        amount_col = _find_match(columns, _AMOUNT_PATTERNS, used)
        if amount_col:
            used.add(amount_col)
        elif inflow_col and not outflow_col:
            # A lone revenue/sales/amount-like column should act as single amount if no outflow exists
            pass

    balance_col = _find_match(columns, _BALANCE_PATTERNS, used)
    if balance_col:
        used.add(balance_col)

    type_col = _find_match(columns, _TYPE_PATTERNS, used)
    if type_col:
        used.add(type_col)

    category_col = _find_match(columns, _CATEGORY_PATTERNS, used)
    if category_col:
        used.add(category_col)

    desc_col = _find_match(columns, _DESC_PATTERNS, used)
    if desc_col:
        used.add(desc_col)

    return ColumnMapping(
        date=date_col,
        amount=amount_col,
        inflow=inflow_col,
        outflow=outflow_col,
        type=type_col,
        category=category_col,
        description=desc_col,
        balance=balance_col,
    )
