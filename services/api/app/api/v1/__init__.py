"""Versioned API v1 router."""

from fastapi import APIRouter

from app.api.v1.businesses import router as businesses_router
from app.api.v1.forecasts import router as forecasts_router
from app.api.v1.intelligence import router as intelligence_router
from app.api.v1.processing import router as processing_router
from app.api.v1.scenarios import router as scenarios_router
from app.api.v1.uploads import router as uploads_router

api_v1_router = APIRouter(prefix="/api/v1")
api_v1_router.include_router(businesses_router)
api_v1_router.include_router(uploads_router)
api_v1_router.include_router(processing_router)
api_v1_router.include_router(forecasts_router)
api_v1_router.include_router(intelligence_router)
api_v1_router.include_router(scenarios_router)
