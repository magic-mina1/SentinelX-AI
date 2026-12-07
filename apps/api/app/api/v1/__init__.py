"""API v1 route package."""

from fastapi import APIRouter

from app.api.v1 import (
    assistant,
    auth,
    automation,
    dashboard,
    events,
    health,
    incidents,
    integrations,
    reports,
    investigations,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(assistant.router, prefix="/assistant", tags=["assistant"])
api_router.include_router(integrations.router, prefix="/integrations", tags=["integrations"])
api_router.include_router(events.router, prefix="/events", tags=["events"])
api_router.include_router(incidents.router, prefix="/incidents", tags=["incidents"])
api_router.include_router(reports.router, prefix="/reports", tags=["reports"])
api_router.include_router(investigations.router, prefix="/investigations", tags=["investigations"])
api_router.include_router(automation.router, prefix="/automation", tags=["automation"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
