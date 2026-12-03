"""Lightweight async Supabase PostgREST & Storage client for server-side calls."""

import logging
from typing import Any

from fastapi import Depends, HTTPException, status
import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger("foresight.supabase")


class SupabaseAdminClient:
    """Server-only HTTP client for Supabase PostgREST and Storage APIs."""

    def __init__(self, url: str, service_role_key: str, timeout: float = 15.0) -> None:
        self.base_url = url.rstrip("/")
        self.service_role_key = service_role_key
        self.timeout = timeout

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = {
            "apikey": self.service_role_key,
            "Authorization": f"Bearer {self.service_role_key}",
            "Content-Type": "application/json",
        }
        if extra:
            headers.update(extra)
        return headers

    async def select(
        self,
        table: str,
        *,
        columns: str = "*",
        filters: dict[str, str] | None = None,
        order: str | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        params: dict[str, str] = {"select": columns}
        if filters:
            params.update(filters)
        if order:
            params["order"] = order
        if limit is not None:
            params["limit"] = str(limit)

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.get(
                f"{self.base_url}/rest/v1/{table}",
                headers=self._headers(),
                params=params,
            )
        return self._handle_json_response(response, table)

    async def insert(
        self,
        table: str,
        payload: dict[str, Any] | list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/rest/v1/{table}",
                headers=self._headers({"Prefer": "return=representation"}),
                json=payload,
            )
        return self._handle_json_response(response, table)

    async def update(
        self,
        table: str,
        payload: dict[str, Any],
        *,
        filters: dict[str, str],
    ) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.patch(
                f"{self.base_url}/rest/v1/{table}",
                headers=self._headers({"Prefer": "return=representation"}),
                params=filters,
                json=payload,
            )
        return self._handle_json_response(response, table)

    async def delete(
        self,
        table: str,
        *,
        filters: dict[str, str],
    ) -> list[dict[str, Any]]:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.delete(
                f"{self.base_url}/rest/v1/{table}",
                headers=self._headers({"Prefer": "return=representation"}),
                params=filters,
            )
        return self._handle_json_response(response, table)

    def _handle_json_response(
        self, response: httpx.Response, table: str
    ) -> list[dict[str, Any]]:
        if response.is_success:
            if not response.content:
                return []
            data = response.json()
            return data if isinstance(data, list) else [data]

        logger.error(
            "Supabase PostgREST error",
            extra={
                "table": table,
                "status_code": response.status_code,
                "body": response.text[:500],
            },
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Database operation on '{table}' failed.",
        )

    async def upload_storage_object(
        self,
        bucket: str,
        path: str,
        content: bytes,
        content_type: str,
    ) -> None:
        headers = {
            "apikey": self.service_role_key,
            "Authorization": f"Bearer {self.service_role_key}",
            "Content-Type": content_type,
            "x-upsert": "true",
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{self.base_url}/storage/v1/object/{bucket}/{path}",
                headers=headers,
                content=content,
            )
        if not response.is_success:
            logger.error(
                "Supabase Storage upload error",
                extra={"bucket": bucket, "path": path, "status_code": response.status_code, "body": response.text[:300]},
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to store uploaded file in secure storage.",
            )

    async def download_storage_object(self, bucket: str, path: str) -> bytes:
        headers = {
            "apikey": self.service_role_key,
            "Authorization": f"Bearer {self.service_role_key}",
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{self.base_url}/storage/v1/object/{bucket}/{path}",
                headers=headers,
            )
        if not response.is_success:
            logger.error(
                "Supabase Storage download error",
                extra={"bucket": bucket, "path": path, "status_code": response.status_code},
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Could not retrieve stored file.",
            )
        return response.content

    async def create_signed_url(
        self, bucket: str, path: str, expires_in: int = 300
    ) -> str:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                f"{self.base_url}/storage/v1/object/sign/{bucket}/{path}",
                headers=self._headers(),
                json={"expiresIn": expires_in},
            )
        if not response.is_success:
            logger.error(
                "Supabase Storage sign error",
                extra={"bucket": bucket, "path": path, "status_code": response.status_code},
            )
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Could not generate signed file URL.",
            )
        data = response.json()
        signed_path = str(data.get("signedURL") or data.get("signedUrl") or "")
        if signed_path.startswith("http"):
            return signed_path
        if signed_path.startswith("/"):
            return f"{self.base_url}/storage/v1{signed_path}"
        return f"{self.base_url}/storage/v1/{signed_path.lstrip('/')}"

    async def delete_storage_object(self, bucket: str, path: str) -> None:
        headers = {
            "apikey": self.service_role_key,
            "Authorization": f"Bearer {self.service_role_key}",
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.delete(
                f"{self.base_url}/storage/v1/object/{bucket}/{path}",
                headers=headers,
            )
        if not response.is_success and response.status_code != 404:
            logger.warning(
                "Supabase Storage delete warning",
                extra={"bucket": bucket, "path": path, "status_code": response.status_code},
            )


def get_supabase_admin(
    settings: Settings = Depends(get_settings),
) -> SupabaseAdminClient:
    """Resolve the configured server-side Supabase client."""
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase server credentials are not configured on the API.",
        )
    return SupabaseAdminClient(
        url=settings.supabase_url,
        service_role_key=settings.supabase_service_role_key,
    )
