"""Version 1 REST API routers.

Public: health, system info, auth. Organization data requires a signed-in AND approved user;
user management requires an administrator.
"""

from fastapi import APIRouter, Depends

from app.api.v1 import auth_routes, data, health, intel, system, users
from app.auth import require_approved

router = APIRouter(prefix="/api/v1")
router.include_router(health.router)
router.include_router(system.router)
router.include_router(auth_routes.router)
router.include_router(users.router)
router.include_router(data.router, tags=["data"], dependencies=[Depends(require_approved)])
router.include_router(intel.router, tags=["intelligence"], dependencies=[Depends(require_approved)])
