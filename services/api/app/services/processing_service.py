"""Background job orchestration and persistence for financial data processing."""

import asyncio
from datetime import datetime, timezone
import logging
from typing import Any
from uuid import UUID

from fastapi import BackgroundTasks, HTTPException, status

from app.core.supabase_client import SupabaseAdminClient
from app.schemas.processing import (
    FinancialOverviewResponse,
    FinancialTransactionResponse,
    MonthlyFinancialSummaryResponse,
    ProcessingJobResponse,
)
from app.schemas.upload import ColumnMapping, FileFormat
from app.services.business_service import BusinessService
from app.services.processing.pipeline import (
    build_financial_overview,
    build_monthly_summaries,
    normalize_file_rows,
)
from app.services.upload_service import parse_file_by_format

logger = logging.getLogger("foresight.processing")

_JOB_COLUMNS = (
    "id,business_id,user_id,uploaded_file_id,job_type,status,attempts,max_attempts,"
    "result_summary,error_message,started_at,completed_at,created_at,updated_at"
)
_SUMMARY_COLUMNS = (
    "period_month,total_revenue,total_expenses,net_cash_flow,closing_cash_balance,"
    "transaction_count,income_count,expense_count,expense_breakdown,income_breakdown,"
    "has_balance_data,granularity"
)
_TXN_COLUMNS = (
    "id,transaction_date,flow_type,amount,signed_amount,category,category_source,"
    "description,running_balance,row_number"
)


class ProcessingService:
    """Executes financial normalization jobs and computes business summaries."""

    def __init__(self, db: SupabaseAdminClient) -> None:
        self.db = db
        self.businesses = BusinessService(db)

    async def enqueue_file_processing(
        self,
        *,
        user_id: UUID,
        business_id: UUID,
        file_id: UUID,
        background_tasks: BackgroundTasks,
    ) -> ProcessingJobResponse:
        await self.businesses.get_owned(user_id, business_id)

        uploads = await self.db.select(
            "uploaded_files",
            columns="id,status,error_message",
            filters={
                "id": f"eq.{file_id}",
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            limit=1,
        )
        if not uploads:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Uploaded file not found.",
            )

        upload_row = uploads[0]
        if upload_row["status"] not in ("confirmed", "processed"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Confirm the column mapping and preview before processing this file.",
            )

        jobs = await self.db.insert(
            "processing_jobs",
            {
                "business_id": str(business_id),
                "user_id": str(user_id),
                "uploaded_file_id": str(file_id),
                "job_type": "financial_processing",
                "status": "queued",
                "attempts": 0,
                "max_attempts": 3,
                "result_summary": {},
            },
        )
        job = ProcessingJobResponse.model_validate(jobs[0])
        background_tasks.add_task(
            self.run_processing_job,
            job_id=job.id,
            user_id=user_id,
            business_id=business_id,
            file_id=file_id,
        )
        return job

    async def run_processing_job(
        self,
        *,
        job_id: UUID,
        user_id: UUID,
        business_id: UUID,
        file_id: UUID,
    ) -> ProcessingJobResponse:
        """Execute normalization and monthly aggregation with retry tracking."""
        job_rows = await self.db.select(
            "processing_jobs",
            columns=_JOB_COLUMNS,
            filters={"id": f"eq.{job_id}", "user_id": f"eq.{user_id}"},
            limit=1,
        )
        if not job_rows:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found."
            )

        max_attempts = int(job_rows[0].get("max_attempts", 3))
        last_error: str = "Unknown processing failure."

        for attempt in range(1, max_attempts + 1):
            started_at = datetime.now(timezone.utc).isoformat()
            await self.db.update(
                "processing_jobs",
                {
                    "status": "running",
                    "attempts": attempt,
                    "started_at": started_at,
                    "error_message": None,
                },
                filters={"id": f"eq.{job_id}"},
            )
            await self.db.update(
                "uploaded_files",
                {"status": "processing"},
                filters={"id": f"eq.{file_id}", "user_id": f"eq.{user_id}"},
            )

            try:
                summary = await self._process_single_file(
                    user_id=user_id, business_id=business_id, file_id=file_id
                )
                completed_rows = await self.db.update(
                    "processing_jobs",
                    {
                        "status": "completed",
                        "result_summary": summary,
                        "completed_at": datetime.now(timezone.utc).isoformat(),
                    },
                    filters={"id": f"eq.{job_id}"},
                )
                await self.db.update(
                    "uploaded_files",
                    {"status": "processed"},
                    filters={"id": f"eq.{file_id}", "user_id": f"eq.{user_id}"},
                )
                logger.info(
                    "Financial processing job completed",
                    extra={"job_id": str(job_id), "business_id": str(business_id), **summary},
                )
                return ProcessingJobResponse.model_validate(completed_rows[0])
            except HTTPException as exc:
                last_error = str(exc.detail)
                # Non-transient validation/missing-data errors should not retry blindly
                if exc.status_code < 500:
                    break
            except Exception as exc:  # pragma: no cover - transient failure path
                last_error = str(exc)
                logger.warning(
                    "Processing attempt failed",
                    extra={"job_id": str(job_id), "attempt": attempt, "error": last_error},
                )
                if attempt < max_attempts:
                    await asyncio.sleep(0.2 * attempt)

        await self.db.update(
            "uploaded_files",
            {"status": "confirmed"},
            filters={"id": f"eq.{file_id}", "user_id": f"eq.{user_id}"},
        )
        failed_rows = await self.db.update(
            "processing_jobs",
            {
                "status": "failed",
                "error_message": last_error,
                "completed_at": datetime.now(timezone.utc).isoformat(),
            },
            filters={"id": f"eq.{job_id}"},
        )
        return ProcessingJobResponse.model_validate(failed_rows[0])

    async def _process_single_file(
        self, *, user_id: UUID, business_id: UUID, file_id: UUID
    ) -> dict[str, Any]:
        file_rows = await self.db.select(
            "uploaded_files",
            columns="id,file_format,storage_bucket,storage_path,selected_sheet,column_mapping",
            filters={
                "id": f"eq.{file_id}",
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            limit=1,
        )
        if not file_rows:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Uploaded file not found."
            )

        file_row = file_rows[0]
        raw_bytes = await self.db.download_storage_object(
            file_row["storage_bucket"], file_row["storage_path"]
        )
        file_format: FileFormat = file_row["file_format"]
        parsed = parse_file_by_format(
            raw_bytes, file_format, selected_sheet=file_row.get("selected_sheet")
        )
        mapping = ColumnMapping.model_validate(file_row.get("column_mapping") or {})
        norm_result = normalize_file_rows(parsed.rows, mapping)

        if not norm_result.transactions:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No valid financial transactions remained after normalization.",
            )

        # Replace prior normalized rows for this file so reprocessing is idempotent
        await self.db.delete(
            "financial_transactions",
            filters={
                "uploaded_file_id": f"eq.{file_id}",
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
        )

        payload_rows = [
            {
                "business_id": str(business_id),
                "user_id": str(user_id),
                "uploaded_file_id": str(file_id),
                "transaction_date": txn.transaction_date.isoformat(),
                "flow_type": txn.flow_type,
                "amount": txn.amount,
                "signed_amount": txn.signed_amount,
                "category": txn.category,
                "category_source": txn.category_source,
                "description": txn.description,
                "running_balance": txn.running_balance,
                "row_number": txn.row_number,
            }
            for txn in norm_result.transactions
        ]

        batch_size = 500
        for i in range(0, len(payload_rows), batch_size):
            await self.db.insert("financial_transactions", payload_rows[i : i + batch_size])

        summaries = await self.rebuild_business_summaries(user_id, business_id)
        return {
            "transactions_stored": len(norm_result.transactions),
            "skipped_invalid_rows": norm_result.skipped_invalid_rows,
            "skipped_duplicate_rows": norm_result.skipped_duplicate_rows,
            "months_reconstructed": len(summaries),
            "has_balance_data": any(s.has_balance_data for s in summaries),
            "granularity": summaries[-1].granularity if summaries else "monthly_summary",
        }

    async def rebuild_business_summaries(
        self, user_id: UUID, business_id: UUID
    ) -> list[MonthlyFinancialSummaryResponse]:
        """Recompute monthly_financial_summaries from all stored transactions."""
        all_txns = await self.db.select(
            "financial_transactions",
            columns=_TXN_COLUMNS,
            filters={
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            order="transaction_date.asc,row_number.asc",
        )
        summaries = build_monthly_summaries(all_txns)

        await self.db.delete(
            "monthly_financial_summaries",
            filters={
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
        )

        if summaries:
            rows = [
                {
                    "business_id": str(business_id),
                    "user_id": str(user_id),
                    "period_month": s.period_month.isoformat(),
                    "total_revenue": s.total_revenue,
                    "total_expenses": s.total_expenses,
                    "net_cash_flow": s.net_cash_flow,
                    "closing_cash_balance": s.closing_cash_balance,
                    "transaction_count": s.transaction_count,
                    "income_count": s.income_count,
                    "expense_count": s.expense_count,
                    "expense_breakdown": s.expense_breakdown,
                    "income_breakdown": s.income_breakdown,
                    "has_balance_data": s.has_balance_data,
                    "granularity": s.granularity,
                }
                for s in summaries
            ]
            await self.db.insert("monthly_financial_summaries", rows)

        return summaries

    async def list_jobs(
        self, user_id: UUID, business_id: UUID
    ) -> list[ProcessingJobResponse]:
        await self.businesses.get_owned(user_id, business_id)
        rows = await self.db.select(
            "processing_jobs",
            columns=_JOB_COLUMNS,
            filters={
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            order="created_at.desc",
            limit=20,
        )
        return [ProcessingJobResponse.model_validate(r) for r in rows]

    async def get_job(
        self, user_id: UUID, business_id: UUID, job_id: UUID
    ) -> ProcessingJobResponse:
        await self.businesses.get_owned(user_id, business_id)
        rows = await self.db.select(
            "processing_jobs",
            columns=_JOB_COLUMNS,
            filters={
                "id": f"eq.{job_id}",
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            limit=1,
        )
        if not rows:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Processing job not found."
            )
        return ProcessingJobResponse.model_validate(rows[0])

    async def get_financial_overview(
        self, user_id: UUID, business_id: UUID
    ) -> FinancialOverviewResponse:
        await self.businesses.get_owned(user_id, business_id)
        summary_rows = await self.db.select(
            "monthly_financial_summaries",
            columns=_SUMMARY_COLUMNS,
            filters={
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            order="period_month.asc",
        )
        txn_rows = await self.db.select(
            "financial_transactions",
            columns=_TXN_COLUMNS,
            filters={
                "business_id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            order="transaction_date.desc,row_number.desc",
            limit=25,
        )
        summaries = [
            MonthlyFinancialSummaryResponse.model_validate(r) for r in summary_rows
        ]
        recent_txns = [
            FinancialTransactionResponse.model_validate(r) for r in txn_rows
        ]
        return build_financial_overview(
            business_id=business_id,
            monthly_summaries=summaries,
            recent_transactions=recent_txns,
        )
