"""Authenticated business profile REST endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.supabase_client import SupabaseAdminClient, get_supabase_admin
from app.schemas.business import BusinessCreate, BusinessResponse, BusinessUpdate
from app.services.business_service import BusinessService

router = APIRouter(prefix="/businesses", tags=["businesses"])


def _service(db: SupabaseAdminClient = Depends(get_supabase_admin)) -> BusinessService:
    return BusinessService(db)


@router.get("", response_model=list[BusinessResponse])
async def list_businesses(
    user: AuthenticatedUser = Depends(get_current_user),
    service: BusinessService = Depends(_service),
) -> list[BusinessResponse]:
    """Return all businesses owned by the authenticated user."""
    return await service.list_for_user(user.id)


@router.post("", response_model=BusinessResponse, status_code=status.HTTP_201_CREATED)
async def create_business(
    payload: BusinessCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    service: BusinessService = Depends(_service),
) -> BusinessResponse:
    """Create a new business profile for the authenticated user."""
    return await service.create(user.id, payload)


@router.get("/{business_id}", response_model=BusinessResponse)
async def get_business(
    business_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    service: BusinessService = Depends(_service),
) -> BusinessResponse:
    """Return a single business owned by the authenticated user."""
    return await service.get_owned(user.id, business_id)


@router.patch("/{business_id}", response_model=BusinessResponse)
async def update_business(
    business_id: UUID,
    payload: BusinessUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    service: BusinessService = Depends(_service),
) -> BusinessResponse:
    """Update a business profile owned by the authenticated user."""
    return await service.update(user.id, business_id, payload)


@router.delete("/{business_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_business(
    business_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    service: BusinessService = Depends(_service),
) -> Response:
    """Delete a business profile owned by the authenticated user."""
    await service.delete(user.id, business_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
