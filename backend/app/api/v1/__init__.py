"""Version 1 REST API routers."""

from fastapi import APIRouter

from app.api.v1 import data, health, intel, system

router = APIRouter(prefix="/api/v1")
router.include_router(health.router)
router.include_router(system.router)
router.include_router(data.router, tags=["data"])
router.include_router(intel.router, tags=["intelligence"])
