"""Anthropic four-agent MAS endpoints (/mas/status, /mas/runs, /mas/analyze, /mas/models)."""

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from ai.llm_security import sanitize_error_message
from ai.mas.client import (
    AnthropicClient,
    AnthropicConfigError,
    AnthropicError,
    AnthropicHTTPError,
    normalize_anthropic_base_url,
)
from ai.mas.pipeline import agent_metadata
from ai.mas.schemas import MasSchemaError
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import CurrentUser, get_current_user, require_roles
from app.schemas.mas import (
    MasModelsResponse,
    MasRunListResponse,
    MasRunOut,
    MasRunRequest,
    MasStatusResponse,
)
from app.services.mas_service import MasService

router = APIRouter()


def get_anthropic_client(settings: Settings = Depends(get_settings)) -> AnthropicClient:
    """Build the Anthropic client from env config; 503 when no key is configured."""
    raw_key = settings.anthropic_api_key
    key = raw_key.get_secret_value() if raw_key is not None else ""
    if not key.strip():
        raise AppError(
            status_code=503,
            code="MAS_NOT_CONFIGURED",
            message="Anthropic MAS is not configured: ANTHROPIC_API_KEY is missing.",
        )
    try:
        return AnthropicClient(
            api_key=key,
            base_url=settings.anthropic_base_url,
            version=settings.anthropic_version,
            timeout_seconds=settings.anthropic_timeout_seconds,
            max_retries=settings.anthropic_max_retries,
            backoff_seconds=settings.anthropic_retry_backoff_seconds,
        )
    except AnthropicConfigError as exc:
        raise AppError(
            status_code=503,
            code="MAS_NOT_CONFIGURED",
            message=sanitize_error_message(exc, max_length=300),
        ) from None


def _map_error(exc: Exception, client: AnthropicClient | None = None) -> AppError:
    if isinstance(exc, AnthropicConfigError):
        return AppError(
            status_code=503,
            code="MAS_NOT_CONFIGURED",
            message=sanitize_error_message(exc, max_length=300),
        )
    if isinstance(exc, MasSchemaError):
        return AppError(
            status_code=502,
            code="MAS_INVALID_OUTPUT",
            message=sanitize_error_message(exc, max_length=500),
        )
    if isinstance(exc, AnthropicHTTPError):
        return AppError(
            status_code=502,
            code="MAS_PROVIDER_ERROR",
            message=sanitize_error_message(
                f"Anthropic provider error ({exc.status_code}): {exc.message}",
                max_length=500,
            ),
        )
    if isinstance(exc, AnthropicError):
        return AppError(
            status_code=502,
            code="MAS_PROVIDER_ERROR",
            message=sanitize_error_message(exc, max_length=500),
        )
    return AppError(
        status_code=502,
        code="MAS_RUN_FAILED",
        message="MAS run failed",
    )


@router.get("/status", response_model=MasStatusResponse)
async def mas_status(
    user: CurrentUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> MasStatusResponse:
    """Report MAS configuration state without exposing credentials."""
    key = settings.anthropic_api_key
    configured = bool(key and key.get_secret_value().strip())
    base_url: str | None
    error: str | None = None
    try:
        base_url = normalize_anthropic_base_url(settings.anthropic_base_url)
    except AnthropicConfigError as exc:
        base_url = None
        error = sanitize_error_message(exc, max_length=200)
    if error is not None:
        configured = False
    return MasStatusResponse(
        configured=configured,
        model=settings.anthropic_model,
        base_url=base_url,
        version=settings.anthropic_version,
        max_tokens=settings.anthropic_max_tokens,
        live=configured,
        agents=agent_metadata(),
        error=error,
    )


@router.get("/models", response_model=MasModelsResponse)
async def mas_models(
    client: AnthropicClient = Depends(get_anthropic_client),
    user: CurrentUser = Depends(require_roles("admin", "analyst")),
) -> MasModelsResponse:
    """Discover provider models through ``GET {base}/v1/models`` (live provider call)."""
    try:
        models = await client.list_models()
    except AnthropicError as exc:
        raise _map_error(exc, client) from None
    return MasModelsResponse(models=models)


async def _execute_run(
    payload: MasRunRequest,
    request: Request,
    actor: CurrentUser,
    db: AsyncSession,
    settings: Settings,
    client: AnthropicClient,
) -> MasRunOut:
    service = MasService(db)
    try:
        return await service.run(
            payload,
            actor_id=UUID(actor.id),
            client=client,
            model=settings.anthropic_model,
            max_tokens=settings.anthropic_max_tokens,
        )
    except AppError:
        raise
    except Exception as exc:
        raise _map_error(exc, client) from None


@router.post(
    "/runs",
    response_model=MasRunOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_roles("admin", "analyst"))],
)
async def create_mas_run(
    payload: MasRunRequest,
    request: Request,
    actor: CurrentUser = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    client: AnthropicClient = Depends(get_anthropic_client),
) -> MasRunOut:
    """Run the Anthropic four-agent pipeline and persist the mas_runs record."""
    return await _execute_run(payload, request, actor, db, settings, client)


@router.post(
    "/analyze",
    response_model=MasRunOut,
    dependencies=[Depends(require_roles("admin", "analyst"))],
)
async def analyze_with_mas(
    payload: MasRunRequest,
    request: Request,
    actor: CurrentUser = Depends(require_roles("admin", "analyst")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
    client: AnthropicClient = Depends(get_anthropic_client),
) -> MasRunOut:
    """Alias for POST /mas/runs returning 200 for UI convenience."""
    return await _execute_run(payload, request, actor, db, settings, client)


@router.get("/runs", response_model=MasRunListResponse)
async def list_mas_runs(
    incident_id: UUID | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MasRunListResponse:
    """List stored MAS runs (viewers only see their own runs)."""
    return await MasService(db).list_runs(
        user_id=UUID(user.id),
        role=user.role,
        incident_id=incident_id,
        limit=limit,
        offset=offset,
    )


@router.get("/runs/{run_id}", response_model=MasRunOut)
async def get_mas_run(
    run_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MasRunOut:
    """Fetch one MAS run with all four agent outputs."""
    return await MasService(db).get_run(run_id, user_id=UUID(user.id), role=user.role)
