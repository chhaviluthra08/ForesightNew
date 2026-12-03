"""Foresight API process. Phase 1 exposes the health check only."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import api_v1_router
from app.core.config import get_settings
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger("foresight.api")

app = FastAPI(
    title="Foresight API",
    version="0.1.0",
    summary="Financial intelligence service for Foresight.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(api_v1_router)

logger.info(
    "API configured",
    extra={"env": settings.app_env, "origins": settings.cors_origin_list},
)


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "service": "foresight-api",
        "version": app.version,
        "environment": settings.app_env,
    }
