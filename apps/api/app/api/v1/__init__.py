"""API v1 route package."""

from fastapi import APIRouter

from app.api.v1 import (
    agents,
    assistant,
    audit,
    auth,
    automation,
    dashboard,
    events,
    health,
    incidents,
    integrations,
    investigations,
    mas,
    notifications,
    reports,
    response_actions,
    search,
    settings,
    telemetry,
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
api_router.include_router(response_actions.router, prefix="/response-actions", tags=["response-actions"])
api_router.include_router(agents.router, prefix="/agents", tags=["agents"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
api_router.include_router(notifications.router, prefix="/notifications", tags=["notifications"])
api_router.include_router(search.router, prefix="/search", tags=["search"])
api_router.include_router(telemetry.router, prefix="/telemetry", tags=["telemetry"])
api_router.include_router(settings.router, prefix="/settings", tags=["settings"])
api_router.include_router(mas.router, prefix="/mas", tags=["mas"])
api_router.include_router(audit.router, prefix="/audit-logs", tags=["audit"])
api_router.include_router(audit.router, prefix="/settings/audit-logs", tags=["audit"])
