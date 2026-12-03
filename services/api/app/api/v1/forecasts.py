"""Authenticated financial forecasting and backtest comparison endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.supabase_client import SupabaseAdminClient, get_supabase_admin
from app.schemas.forecast import ForecastResponse
from app.services.forecast_service import ForecastService

router = APIRouter(prefix="/businesses/{business_id}/forecasts", tags=["forecasts"])


def _service(db: SupabaseAdminClient = Depends(get_supabase_admin)) -> ForecastService:
    return ForecastService(db)


@router.post("", response_model=ForecastResponse, status_code=status.HTTP_201_CREATED)
async def create_forecast(
    business_id: UUID,
    horizon_days: int = Query(default=90, enum=[30, 60, 90]),
    user: AuthenticatedUser = Depends(get_current_user),
    service: ForecastService = Depends(_service),
) -> ForecastResponse:
    """Evaluate eligible models via chronological backtesting and generate forecasts."""
    return await service.generate_and_save(
        user.id, business_id, horizon_days=horizon_days
    )


@router.get("/latest", response_model=ForecastResponse)
async def get_latest_forecast(
    business_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ForecastService = Depends(_service),
) -> ForecastResponse:
    """Return the most recent forecast for a business owned by the caller."""
    return await service.get_latest(user.id, business_id)


@router.get("", response_model=list[ForecastResponse])
async def list_forecasts(
    business_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    service: ForecastService = Depends(_service),
) -> list[ForecastResponse]:
    """List saved forecast runs for a business owned by the caller."""
    return await service.list_forecasts(user.id, business_id)
