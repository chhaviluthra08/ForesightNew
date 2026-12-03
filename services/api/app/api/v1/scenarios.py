"""Assumption-driven scenario simulation endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.supabase_client import SupabaseAdminClient, get_supabase_admin
from app.schemas.intelligence import ScenarioAssumptions, ScenarioResponse
from app.services.scenario_service import ScenarioService

router = APIRouter(prefix="/businesses/{business_id}/scenarios", tags=["scenarios"])


def _service(db: SupabaseAdminClient = Depends(get_supabase_admin)) -> ScenarioService:
    return ScenarioService(db)


@router.post("/simulate", response_model=ScenarioResponse)
async def simulate_scenario(
    business_id: UUID,
    payload: ScenarioAssumptions,
    horizon_days: int = Query(default=90, enum=[30, 60, 90]),
    user: AuthenticatedUser = Depends(get_current_user),
    service: ScenarioService = Depends(_service),
) -> ScenarioResponse:
    """Recalculate projections from modified underlying financial assumptions."""
    return await service.simulate(
        user.id, business_id, payload, horizon_days=horizon_days
    )


@router.get("", response_model=list[ScenarioResponse])
async def list_scenarios(
    business_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ScenarioService = Depends(_service),
) -> list[ScenarioResponse]:
    """List saved scenario runs for a business owned by the caller."""
    return await service.list_scenarios(user.id, business_id)
