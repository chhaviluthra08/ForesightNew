"""Business profile domain service enforcing user ownership."""

from typing import Any
from uuid import UUID

from fastapi import HTTPException, status

from app.core.supabase_client import SupabaseAdminClient
from app.schemas.business import BusinessCreate, BusinessResponse, BusinessUpdate

_BUSINESS_COLUMNS = (
    "id,user_id,name,industry,location,currency,business_size,reporting_frequency,"
    "created_at,updated_at"
)


class BusinessService:
    """Encapsulates business profile CRUD isolated per authenticated user."""

    def __init__(self, db: SupabaseAdminClient) -> None:
        self.db = db

    async def list_for_user(self, user_id: UUID) -> list[BusinessResponse]:
        rows = await self.db.select(
            "businesses",
            columns=_BUSINESS_COLUMNS,
            filters={"user_id": f"eq.{user_id}"},
            order="created_at.asc",
        )
        return [BusinessResponse.model_validate(row) for row in rows]

    async def get_owned(self, user_id: UUID, business_id: UUID) -> BusinessResponse:
        rows = await self.db.select(
            "businesses",
            columns=_BUSINESS_COLUMNS,
            filters={
                "id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
            limit=1,
        )
        if not rows:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Business not found.",
            )
        return BusinessResponse.model_validate(rows[0])

    async def create(self, user_id: UUID, payload: BusinessCreate) -> BusinessResponse:
        record: dict[str, Any] = {
            "user_id": str(user_id),
            "name": payload.name,
            "industry": payload.industry,
            "location": payload.location,
            "currency": payload.currency,
            "business_size": payload.business_size,
            "reporting_frequency": payload.reporting_frequency,
        }
        rows = await self.db.insert("businesses", record)
        if not rows:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Business could not be created.",
            )
        return BusinessResponse.model_validate(rows[0])

    async def update(
        self, user_id: UUID, business_id: UUID, payload: BusinessUpdate
    ) -> BusinessResponse:
        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return await self.get_owned(user_id, business_id)

        rows = await self.db.update(
            "businesses",
            updates,
            filters={
                "id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
        )
        if not rows:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Business not found.",
            )
        return BusinessResponse.model_validate(rows[0])

    async def delete(self, user_id: UUID, business_id: UUID) -> None:
        rows = await self.db.delete(
            "businesses",
            filters={
                "id": f"eq.{business_id}",
                "user_id": f"eq.{user_id}",
            },
        )
        if not rows:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Business not found.",
            )
