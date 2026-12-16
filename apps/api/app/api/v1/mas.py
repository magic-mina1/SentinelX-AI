"""Anthropic four-agent MAS endpoints (/mas/status, /mas/runs, /mas/analyze, /mas/models)."""

from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from typing import Any
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ai.llm_security import sanitize_error_message
from ai.mas.client import (
    AnthropicClient,
    AnthropicConfigError,
    AnthropicError,
    AnthropicHTTPError,
    NvidiaNimClient,
    normalize_anthropic_base_url,
)
from ai.mas.pipeline import agent_metadata
from ai.mas.schemas import MasSchemaError
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.errors import AppError, _error_payload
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


def _is_nvidia_provider(settings: Settings) -> bool:
    """Detect whether the configured provider is NVIDIA NIM."""
    provider = (getattr(settings, "llm_provider", "") or "").strip().lower()
    if provider == "nvidia":
        return True
    base_url = (settings.anthropic_base_url or "").strip().lower()
    return "integrate.api.nvidia.com" in base_url


def get_anthropic_client(settings: Settings = Depends(get_settings)) -> Any:
    """Build the MAS client from env config; 503 when no key is configured.

    Selects ``NvidiaNimClient`` when ``LLM_PROVIDER=nvidia`` or the base URL
    contains ``integrate.api.nvidia.com``; otherwise uses ``AnthropicClient``.
    """
    # Resolve the API key: prefer anthropic_api_key, fall back to llm_api_key.
    raw_key = settings.anthropic_api_key
    key = raw_key.get_secret_value() if raw_key is not None else ""
    if not key.strip():
        # Fall back to LLM_API_KEY for NVIDIA
        llm_key = settings.llm_api_key
        key = llm_key.get_secret_value() if llm_key is not None else ""
    if not key.strip():
        raise AppError(
            status_code=503,
            code="MAS_NOT_CONFIGURED",
            message="MAS is not configured: API key is missing.",
        )

    try:
        if _is_nvidia_provider(settings):
            return NvidiaNimClient(
                api_key=key,
                base_url=settings.anthropic_base_url or settings.llm_base_url,
                timeout_seconds=settings.anthropic_timeout_seconds,
                max_retries=settings.anthropic_max_retries,
                backoff_seconds=settings.anthropic_retry_backoff_seconds,
            )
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


def _get_client_or_none(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AnthropicClient | None:
    """Return the Anthropic client or None when not configured (no key).

    Used by /analyze so input validation (422) runs before the 503 key check.
    Honors ``app.dependency_overrides[get_anthropic_client]`` (used by tests)
    by consulting the registry directly, since a plain function call would
    bypass FastAPI's override mechanism.
    """
    override = request.app.dependency_overrides.get(get_anthropic_client)
    if override is not None:
        try:
            return override()
        except TypeError:
            return override(settings)  # type: ignore[operator]
    try:
        return get_anthropic_client(settings)
    except AppError:
        return None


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
    raw_base = settings.anthropic_base_url
    try:
        base_url = normalize_anthropic_base_url(raw_base)
    except AnthropicConfigError as exc:
        base_url = None
        error = sanitize_error_message(exc, max_length=200)
        configured = False
    provider = _provider_from_base_url(raw_base) if base_url is not None else "anthropic"
    return MasStatusResponse(
        configured=configured,
        provider=provider,
        model=settings.anthropic_model,
        base_url=base_url,
        version=settings.anthropic_version,
        max_tokens=settings.anthropic_max_tokens,
        live=configured,
        agents=agent_metadata(),
        error=error,
    )


def _provider_from_base_url(base_url: str | None) -> str:
    """Derive a readable provider label from the configured base URL.

    Only the host is used so keys, paths, and query strings are never exposed.
    """
    if base_url is None:
        return "anthropic"
    try:
        parsed = urlsplit(base_url)
        host = parsed.hostname or base_url
    except ValueError:
        host = base_url
    host = (host or "").casefold()
    if "anthropic.com" in host:
        return "anthropic"
    if "mwapi" in host:
        return "mwapi"
    return host or "anthropic"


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
    client: AnthropicClient | None = Depends(_get_client_or_none),
) -> MasRunOut:
    """Alias for POST /mas/runs returning 200 for UI convenience.

    Input resolution runs first so an empty body returns 422 before the
    503 MAS_NOT_CONFIGURED key check. When no key is configured, the
    merged input events are included in the 503 response.
    """
    service = MasService(db)
    # 1. Resolve inputs - raises 422 for empty body, 404 for missing incident
    events, _, _ = await service._resolve_inputs(payload)

    # 2. Check configuration - return 503 with merged events when no client
    if client is None:
        payload_data = _error_payload(
            request,
            "MAS_NOT_CONFIGURED",
            "Anthropic MAS is not configured: ANTHROPIC_API_KEY is missing.",
        )
        payload_data["input_events"] = events
        return JSONResponse(status_code=503, content=payload_data)

    # 3. Execute with client (injected or overridden in tests)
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
