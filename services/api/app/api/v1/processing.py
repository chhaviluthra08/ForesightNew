"""Financial processing job endpoints and aggregated financial overview."""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, status

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.supabase_client import SupabaseAdminClient, get_supabase_admin
from app.schemas.processing import FinancialOverviewResponse, ProcessingJobResponse
from app.services.processing_service import ProcessingService

router = APIRouter(prefix="/businesses/{business_id}", tags=["processing"])


def _service(
    db: SupabaseAdminClient = Depends(get_supabase_admin),
) -> ProcessingService:
    return ProcessingService(db)


@router.post(
    "/uploads/{file_id}/process",
    response_model=ProcessingJobResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def process_confirmed_upload(
    business_id: UUID,
    file_id: UUID,
    background_tasks: BackgroundTasks,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ProcessingService = Depends(_service),
) -> ProcessingJobResponse:
    """Queue background normalization and cash-flow aggregation for a confirmed upload."""
    return await service.enqueue_file_processing(
        user_id=user.id,
        business_id=business_id,
        file_id=file_id,
        background_tasks=background_tasks,
    )


@router.get("/jobs", response_model=list[ProcessingJobResponse])
async def list_processing_jobs(
    business_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ProcessingService = Depends(_service),
) -> list[ProcessingJobResponse]:
    """List recent processing jobs for a business owned by the caller."""
    return await service.list_jobs(user.id, business_id)


@router.get("/jobs/{job_id}", response_model=ProcessingJobResponse)
async def get_processing_job(
    business_id: UUID,
    job_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ProcessingService = Depends(_service),
) -> ProcessingJobResponse:
    """Poll status and result summary of a processing job."""
    return await service.get_job(user.id, business_id, job_id)


@router.get("/financials", response_model=FinancialOverviewResponse)
async def get_business_financials(
    business_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ProcessingService = Depends(_service),
) -> FinancialOverviewResponse:
    """Return calculated historical metrics, monthly cash flows, and category breakdowns."""
    return await service.get_financial_overview(user.id, business_id)
