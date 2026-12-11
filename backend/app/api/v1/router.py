"""Top-level API v1 router registration."""

from fastapi import APIRouter

from app.api.v1 import (
    admin,
    analytics,
    auth,
    cameras,
    health,
    internal,
    reports,
    users,
    vehicles,
    videos,
    violations,
    ws,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(cameras.router)
api_router.include_router(videos.router)
api_router.include_router(violations.router)
api_router.include_router(vehicles.router)
api_router.include_router(analytics.router)
api_router.include_router(reports.router)
api_router.include_router(admin.router)
api_router.include_router(internal.router)
api_router.include_router(ws.router)
