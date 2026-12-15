"""Global search across incidents, events, investigations, and MITRE techniques."""

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.core.security import CurrentUser, get_current_user
from app.schemas.search import SearchResponse
from app.services.search_service import SearchService

router = APIRouter()


@router.get("", response_model=SearchResponse)
async def global_search(
    request: Request,
    q: str = Query(default="", max_length=100),
    limit: int = Query(default=5, ge=1, le=20),
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SearchResponse:
    """Search across SOC entities; rate-limited per authenticated user."""
    enforce_rate_limit(
        request,
        scope="search",
        limit=settings.search_rate_limit_requests,
        window_seconds=settings.search_rate_limit_window_seconds,
        key_suffix=user.id,
        settings=settings,
    )
    return await SearchService(db).search(q, limit=limit)
