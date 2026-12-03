"""Financial normalization, categorization, and cash-flow aggregation services."""

from app.services.processing.categorizer import categorize_transaction
from app.services.processing.pipeline import (
    FileNormalizationResult,
    NormalizedTransaction,
    build_financial_overview,
    build_monthly_summaries,
    infer_granularity,
    normalize_file_rows,
)

__all__ = [
    "FileNormalizationResult",
    "NormalizedTransaction",
    "build_financial_overview",
    "build_monthly_summaries",
    "categorize_transaction",
    "infer_granularity",
    "normalize_file_rows",
]
