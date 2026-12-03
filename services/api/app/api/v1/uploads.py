"""Authenticated financial file upload, mapping, and confirmation endpoints."""

from uuid import UUID

from fastapi import APIRouter, Depends, File, Response, UploadFile, status

from app.core.auth import AuthenticatedUser, get_current_user
from app.core.config import Settings, get_settings
from app.core.supabase_client import SupabaseAdminClient, get_supabase_admin
from app.schemas.upload import MappingUpdateRequest, UploadedFileResponse
from app.services.upload_service import UploadService

router = APIRouter(prefix="/businesses/{business_id}/uploads", tags=["uploads"])


def _service(
    db: SupabaseAdminClient = Depends(get_supabase_admin),
    settings: Settings = Depends(get_settings),
) -> UploadService:
    return UploadService(db=db, max_upload_bytes=settings.max_upload_bytes)


@router.get("", response_model=list[UploadedFileResponse])
async def list_uploads(
    business_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    service: UploadService = Depends(_service),
) -> list[UploadedFileResponse]:
    """List all uploaded financial files for a business owned by the caller."""
    return await service.list_uploads(user.id, business_id)


@router.post("", response_model=UploadedFileResponse, status_code=status.HTTP_201_CREATED)
async def upload_financial_file(
    business_id: UUID,
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(get_current_user),
    service: UploadService = Depends(_service),
) -> UploadedFileResponse:
    """Store an uploaded Excel/CSV/PDF file, extract tables, and generate a preview."""
    content = await file.read()
    return await service.create_upload(
        user_id=user.id,
        business_id=business_id,
        filename=file.filename or "upload",
        content_type=file.content_type,
        content=content,
    )


@router.get("/{file_id}", response_model=UploadedFileResponse)
async def get_upload(
    business_id: UUID,
    file_id: UUID,
    signed_url: bool = False,
    user: AuthenticatedUser = Depends(get_current_user),
    service: UploadService = Depends(_service),
) -> UploadedFileResponse:
    """Retrieve upload metadata, preview rows, and optionally a signed storage URL."""
    return await service.get_upload(
        user.id, business_id, file_id, include_signed_url=signed_url
    )


@router.patch("/{file_id}/mapping", response_model=UploadedFileResponse)
async def update_upload_mapping(
    business_id: UUID,
    file_id: UUID,
    payload: MappingUpdateRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    service: UploadService = Depends(_service),
) -> UploadedFileResponse:
    """Re-parse the selected sheet with manual column mappings and refresh preview."""
    return await service.update_mapping(user.id, business_id, file_id, payload)


@router.post("/{file_id}/confirm", response_model=UploadedFileResponse)
async def confirm_upload(
    business_id: UUID,
    file_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    service: UploadService = Depends(_service),
) -> UploadedFileResponse:
    """Confirm mapped and validated upload data for downstream financial processing."""
    return await service.confirm_upload(user.id, business_id, file_id)


@router.delete("/{file_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_upload(
    business_id: UUID,
    file_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    service: UploadService = Depends(_service),
) -> Response:
    """Delete an uploaded file from Storage and Postgres."""
    await service.delete_upload(user.id, business_id, file_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
