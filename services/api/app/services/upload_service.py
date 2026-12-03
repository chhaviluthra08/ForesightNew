"""Upload orchestration, Storage persistence, mapping updates, and confirmation."""

import logging
from pathlib import Path
import re
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException, status

from app.core.supabase_client import SupabaseAdminClient
from app.schemas.upload import (
    ColumnMapping,
    DataQualityReport,
    FileFormat,
    MappingUpdateRequest,
    UploadedFileResponse,
)
from app.services.business_service import BusinessService
from app.services.ingestion import (
    FileParseError,
    ParsedTable,
    infer_column_mapping,
    parse_csv_bytes,
    parse_excel_bytes,
    parse_pdf_bytes,
    validate_and_preview,
)

logger = logging.getLogger("foresight.uploads")

_STORAGE_BUCKET = "financial-uploads"
_ALLOWED_EXTENSIONS: dict[str, FileFormat] = {
    ".csv": "csv",
    ".xlsx": "xlsx",
    ".xls": "xls",
    ".pdf": "pdf",
}
_UPLOAD_COLUMNS = (
    "id,business_id,user_id,original_filename,file_format,mime_type,file_size_bytes,"
    "storage_bucket,storage_path,status,available_sheets,selected_sheet,detected_columns,"
    "column_mapping,data_quality_report,preview_rows,row_count,error_message,"
    "confirmed_at,created_at,updated_at"
)


def _sanitize_filename(filename: str) -> str:
    base = Path(filename or "upload").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    return cleaned[:140] or "financial_upload"


def parse_file_by_format(
    content: bytes,
    file_format: FileFormat,
    selected_sheet: str | None = None,
) -> ParsedTable:
    if file_format == "csv":
        return parse_csv_bytes(content)
    if file_format in ("xlsx", "xls"):
        return parse_excel_bytes(content, file_format, selected_sheet=selected_sheet)
    if file_format == "pdf":
        return parse_pdf_bytes(content)
    raise FileParseError(f"Unsupported file format: {file_format}")


class UploadService:
    """Handles financial file uploads, parsing, column mapping, and confirmation."""

    def __init__(self, db: SupabaseAdminClient, max_upload_bytes: int) -> None:
        self.db = db
        self.max_upload_bytes = max_upload_bytes
        self.businesses = BusinessService(db)

    async def list_uploads(
        self, user_id: UUID, business_id: UUID
    ) -> list[UploadedFileResponse]:
        await self.businesses.get_owned(user_id, business_id)
        rows = await self.db.select(
            "uploaded_files",
            columns=_UPLOAD_COLUMNS,
            filters={
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            order="created_at.desc",
        )
        return [UploadedFileResponse.model_validate(row) for row in rows]

    async def get_upload(
        self,
        user_id: UUID,
        business_id: UUID,
        file_id: UUID,
        *,
        include_signed_url: bool = False,
    ) -> UploadedFileResponse:
        await self.businesses.get_owned(user_id, business_id)
        row = await self._get_owned_row(user_id, business_id, file_id)
        model = UploadedFileResponse.model_validate(row)
        if include_signed_url:
            model.signed_url = await self.db.create_signed_url(
                model.storage_bucket, model.storage_path, expires_in=300
            )
        return model

    async def create_upload(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        filename: str,
        content_type: str | None,
        content: bytes,
    ) -> UploadedFileResponse:
        await self.businesses.get_owned(user_id, business_id)

        suffix = Path(filename or "").suffix.lower()
        file_format = _ALLOWED_EXTENSIONS.get(suffix)
        if file_format is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Unsupported file format. Upload .xlsx, .xls, .csv, or .pdf.",
            )

        if not content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty.",
            )
        if len(content) > self.max_upload_bytes:
            max_mb = self.max_upload_bytes // (1024 * 1024)
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"File exceeds the {max_mb} MB upload limit.",
            )

        file_id = uuid4()
        safe_name = _sanitize_filename(filename)
        storage_path = f"{user_id}/{business_id}/{file_id}/{safe_name}"
        mime_type = content_type or "application/octet-stream"

        # Preserve original file in private Supabase Storage before parsing
        await self.db.upload_storage_object(
            _STORAGE_BUCKET, storage_path, content, mime_type
        )

        record: dict[str, Any] = {
            "id": str(file_id),
            "business_id": str(business_id),
            "user_id": str(user_id),
            "original_filename": Path(filename or safe_name).name,
            "file_format": file_format,
            "mime_type": mime_type,
            "file_size_bytes": len(content),
            "storage_bucket": _STORAGE_BUCKET,
            "storage_path": storage_path,
        }

        try:
            parsed = parse_file_by_format(content, file_format)
            mapping = infer_column_mapping(parsed.columns, parsed.rows)
            report, preview = validate_and_preview(parsed.rows, mapping)
            if parsed.extraction_notes:
                report.warnings = [*parsed.extraction_notes, *report.warnings]
            record.update(
                {
                    "status": "awaiting_confirmation",
                    "available_sheets": parsed.available_sheets,
                    "selected_sheet": parsed.selected_sheet,
                    "detected_columns": parsed.columns,
                    "column_mapping": mapping.model_dump(),
                    "data_quality_report": report.model_dump(),
                    "preview_rows": [row.model_dump() for row in preview],
                    "row_count": len(parsed.rows),
                    "error_message": None,
                }
            )
        except FileParseError as exc:
            logger.info(
                "Financial file extraction failed",
                extra={"file_id": str(file_id), "format": file_format, "reason": str(exc)},
            )
            record.update(
                {
                    "status": "failed",
                    "available_sheets": [],
                    "selected_sheet": None,
                    "detected_columns": [],
                    "column_mapping": ColumnMapping().model_dump(),
                    "data_quality_report": DataQualityReport(warnings=[str(exc)]).model_dump(),
                    "preview_rows": [],
                    "row_count": 0,
                    "error_message": str(exc),
                }
            )

        rows = await self.db.insert("uploaded_files", record)
        if not rows:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to save upload metadata.",
            )
        return UploadedFileResponse.model_validate(rows[0])

    async def update_mapping(
        self,
        user_id: UUID,
        business_id: UUID,
        file_id: UUID,
        payload: MappingUpdateRequest,
    ) -> UploadedFileResponse:
        await self.businesses.get_owned(user_id, business_id)
        existing = await self._get_owned_row(user_id, business_id, file_id)
        if existing["status"] == "failed":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot remap a file that failed extraction.",
            )

        raw_bytes = await self.db.download_storage_object(
            existing["storage_bucket"], existing["storage_path"]
        )
        file_format: FileFormat = existing["file_format"]
        target_sheet = payload.selected_sheet or existing.get("selected_sheet")

        try:
            parsed = parse_file_by_format(
                raw_bytes, file_format, selected_sheet=target_sheet
            )
        except FileParseError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(exc),
            ) from exc

        sheet_changed = (
            payload.selected_sheet is not None
            and payload.selected_sheet != existing.get("selected_sheet")
        )
        mapping = (
            infer_column_mapping(parsed.columns, parsed.rows)
            if sheet_changed
            and not any(
                getattr(payload.column_mapping, field)
                for field in ("date", "amount", "inflow", "outflow")
            )
            else payload.column_mapping
        )

        report, preview = validate_and_preview(parsed.rows, mapping)
        if parsed.extraction_notes:
            report.warnings = [*parsed.extraction_notes, *report.warnings]

        updated = await self.db.update(
            "uploaded_files",
            {
                "status": "awaiting_confirmation",
                "available_sheets": parsed.available_sheets,
                "selected_sheet": parsed.selected_sheet,
                "detected_columns": parsed.columns,
                "column_mapping": mapping.model_dump(),
                "data_quality_report": report.model_dump(),
                "preview_rows": [row.model_dump() for row in preview],
                "row_count": len(parsed.rows),
                "confirmed_at": None,
                "error_message": None,
            },
            filters={
                "id": f"eq.{file_id}",
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
        )
        return UploadedFileResponse.model_validate(updated[0])

    async def confirm_upload(
        self,
        user_id: UUID,
        business_id: UUID,
        file_id: UUID,
    ) -> UploadedFileResponse:
        await self.businesses.get_owned(user_id, business_id)
        existing = await self._get_owned_row(user_id, business_id, file_id)
        report = DataQualityReport.model_validate(existing.get("data_quality_report") or {})

        if existing["status"] == "failed" or not report.can_confirm:
            reason = (
                existing.get("error_message")
                or (report.warnings[0] if report.warnings else None)
                or "Map required columns with valid financial rows before confirming."
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=reason,
            )

        from datetime import datetime, timezone

        updated = await self.db.update(
            "uploaded_files",
            {
                "status": "confirmed",
                "confirmed_at": datetime.now(timezone.utc).isoformat(),
            },
            filters={
                "id": f"eq.{file_id}",
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
        )
        return UploadedFileResponse.model_validate(updated[0])

    async def delete_upload(
        self, user_id: UUID, business_id: UUID, file_id: UUID
    ) -> None:
        await self.businesses.get_owned(user_id, business_id)
        existing = await self._get_owned_row(user_id, business_id, file_id)
        await self.db.delete_storage_object(
            existing["storage_bucket"], existing["storage_path"]
        )
        await self.db.delete(
            "uploaded_files",
            filters={
                "id": f"eq.{file_id}",
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
        )
        if existing.get("status") == "processed":
            from app.services.processing_service import ProcessingService

            await ProcessingService(self.db).rebuild_business_summaries(
                user_id, business_id
            )

    async def _get_owned_row(
        self, user_id: UUID, business_id: UUID, file_id: UUID
    ) -> dict[str, Any]:
        rows = await self.db.select(
            "uploaded_files",
            columns=_UPLOAD_COLUMNS,
            filters={
                "id": f"eq.{file_id}",
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            limit=1,
        )
        if not rows:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Uploaded file not found.",
            )
        return rows[0]
