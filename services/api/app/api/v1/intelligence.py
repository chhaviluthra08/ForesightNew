"""Risk intelligence and business recommendation endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.core.supabase_client import SupabaseAdminClient, get_supabase_admin
from app.schemas.intelligence import IntelligenceReportResponse
from app.services.intelligence_service import IntelligenceService

router = APIRouter(prefix="/businesses/{business_id}/intelligence", tags=["intelligence"])


def _service(
    db: SupabaseAdminClient = Depends(get_supabase_admin),
    settings: Settings = Depends(get_settings),
) -> IntelligenceService:
    return IntelligenceService(db=db, settings=settings)


@router.post("/analyze", response_model=IntelligenceReportResponse, status_code=status.HTTP_201_CREATED)
async def analyze_business_intelligence(
    business_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    service: IntelligenceService = Depends(_service),
) -> IntelligenceReportResponse:
    """Compute documented risk alerts, recommendations, and Gemini-grounded explanations."""
    return await service.analyze_and_save(user.id, business_id)


@router.get("", response_model=IntelligenceReportResponse)
async def get_business_intelligence(
    business_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    service: IntelligenceService = Depends(_service),
) -> IntelligenceReportResponse:
    """Return saved risk alerts and recommendations for a business owned by the caller."""
    return await service.get_latest(user.id, business_id)
