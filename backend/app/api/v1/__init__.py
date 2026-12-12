"""Version 1 REST API routers. Everything except health, system info and auth requires sign-in."""

from fastapi import APIRouter, Depends

from app.api.v1 import auth_routes, data, health, intel, system
from app.auth import current_user

router = APIRouter(prefix="/api/v1")
router.include_router(health.router)
router.include_router(system.router)
router.include_router(auth_routes.router)
router.include_router(data.router, tags=["data"], dependencies=[Depends(current_user)])
router.include_router(intel.router, tags=["intelligence"], dependencies=[Depends(current_user)])
