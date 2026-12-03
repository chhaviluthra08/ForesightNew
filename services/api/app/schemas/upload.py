"""Pydantic schemas for uploaded financial files, column mappings, and data quality."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

FileFormat = Literal["csv", "xlsx", "xls", "pdf"]
UploadStatus = Literal[
    "uploaded",
    "awaiting_confirmation",
    "confirmed",
    "processing",
    "processed",
    "failed",
]


class ColumnMapping(BaseModel):
    """Maps source spreadsheet/PDF columns to Foresight's financial schema."""

    date: str | None = None
    amount: str | None = None
    inflow: str | None = None
    outflow: str | None = None
    type: str | None = None
    category: str | None = None
    description: str | None = None
    balance: str | None = None


class PreviewRow(BaseModel):
    row_number: int
    raw: dict[str, Any]
    normalized_date: str | None = None
    normalized_amount: float | None = None
    flow_type: Literal["income", "expense", "unknown"] = "unknown"
    category: str | None = None
    description: str | None = None
    balance: float | None = None
    issues: list[str] = Field(default_factory=list)


class DataQualityReport(BaseModel):
    total_rows: int = 0
    valid_rows: int = 0
    missing_value_count: int = 0
    invalid_date_count: int = 0
    invalid_amount_count: int = 0
    duplicate_row_count: int = 0
    inconsistent_date_formats: bool = False
    detected_date_styles: list[str] = Field(default_factory=list)
    date_range_start: str | None = None
    date_range_end: str | None = None
    months_covered: int = 0
    exceeds_30_months: bool = False
    warnings: list[str] = Field(default_factory=list)
    can_confirm: bool = False


class MappingUpdateRequest(BaseModel):
    selected_sheet: str | None = None
    column_mapping: ColumnMapping


class UploadedFileResponse(BaseModel):
    id: UUID
    business_id: UUID
    user_id: UUID
    original_filename: str
    file_format: FileFormat
    mime_type: str
    file_size_bytes: int
    storage_bucket: str
    storage_path: str
    status: UploadStatus
    available_sheets: list[str] = Field(default_factory=list)
    selected_sheet: str | None = None
    detected_columns: list[str] = Field(default_factory=list)
    column_mapping: ColumnMapping = Field(default_factory=ColumnMapping)
    data_quality_report: DataQualityReport = Field(default_factory=DataQualityReport)
    preview_rows: list[PreviewRow] = Field(default_factory=list)
    row_count: int = 0
    error_message: str | None = None
    signed_url: str | None = None
    confirmed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
