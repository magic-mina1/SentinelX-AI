"""Anthropic four-agent MAS endpoints (/mas/status, /mas/runs, /mas/analyze, /mas/models)."""

from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ai.llm_security import sanitize_error_message
from ai.mas.client import (
    AnthropicClient,
    AnthropicConfigError,
    AnthropicError,
    AnthropicHTTPError,
    FailoverClient,
    JarvisAIClient,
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
NVIDIA_ALLOWED_MODELS = frozenset({"moonshotai/kimi-k3.1-pro", "z-ai/glm-5.3-flash"})


def _is_nvidia_provider(settings: Settings) -> bool:
    """Detect whether the configured provider is NVIDIA NIM."""
    provider = (getattr(settings, "llm_provider", "") or "").strip().lower()
    if provider == "nvidia":
        return True
    if provider == "anthropic":
        return False
    return any(
        "integrate.api.nvidia.com" in (base_url or "").strip().lower()
        for base_url in (settings.llm_base_url, settings.anthropic_base_url)
    )


def _provider_key(settings: Settings, *, nvidia: bool) -> str:
    raw_key = settings.nvidia_api_key if nvidia else settings.anthropic_api_key
    if raw_key is None:
        return ""
    return (
        raw_key.get_secret_value().strip() if hasattr(raw_key, "get_secret_value") else str(raw_key).strip()
    )


def _provider_base_url(settings: Settings, *, nvidia: bool) -> str:
    return settings.llm_base_url if nvidia else settings.anthropic_base_url


def _provider_model(settings: Settings, *, nvidia: bool) -> str:
    return settings.llm_model if nvidia else settings.anthropic_model


def _build_nvidia_client(settings: Settings) -> NvidiaNimClient | None:
    key = _provider_key(settings, nvidia=True)
    if not key:
        return None
    return NvidiaNimClient(
        api_key=key,
        base_url=settings.llm_base_url,
        timeout_seconds=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
        backoff_seconds=settings.llm_retry_backoff_seconds,
        max_backoff_seconds=settings.llm_retry_max_backoff_seconds,
    )


def _jarvis_key(settings: Settings) -> str:
    key = getattr(settings, "jarvisai_api_key", None)
    if key is None:
        return ""
    return key.get_secret_value().strip() if hasattr(key, "get_secret_value") else str(key).strip()


def _build_jarvis_client(settings: Settings) -> JarvisAIClient | None:
    key = _jarvis_key(settings)
    if not key:
        return None
    secondary_model = str(getattr(settings, "jarvisai_fallback_model", "") or "").strip()
    return JarvisAIClient(
        api_key=key,
        base_url=settings.jarvisai_base_url,
        fallback_models=[secondary_model] if secondary_model else [],
        timeout_seconds=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
        backoff_seconds=settings.llm_retry_backoff_seconds,
        max_backoff_seconds=settings.llm_retry_max_backoff_seconds,
    )


def get_anthropic_client(settings: Settings = Depends(get_settings)) -> Any:
    """Build the MAS client from env config; 503 when no key is configured.

    Selects NVIDIA when the configured NVIDIA key and endpoint are present;
    otherwise uses the Anthropic Messages API client.
    """
    nvidia = _build_nvidia_client(settings) if _is_nvidia_provider(settings) else None
    jarvis = _build_jarvis_client(settings) if _is_nvidia_provider(settings) else None
    if nvidia is not None and jarvis is not None:
        return FailoverClient(nvidia, backup=jarvis, backup_model=settings.jarvisai_model)
    if nvidia is not None:
        return nvidia
    if jarvis is not None:
        return FailoverClient(jarvis, backup_model=settings.jarvisai_model)

    nvidia_provider = _is_nvidia_provider(settings)
    key = _provider_key(settings, nvidia=False)
    if not key.strip():
        raise AppError(
            status_code=503,
            code="MAS_NOT_CONFIGURED",
            message=(
                "MAS is not configured: NVIDIA_API_KEY is missing."
                if nvidia_provider
                else "MAS is not configured: ANTHROPIC_API_KEY is missing."
            ),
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
                f"AI provider error ({exc.status_code}): {exc.message}",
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
    nvidia = _is_nvidia_provider(settings)
    nvidia_key = _provider_key(settings, nvidia=True) if nvidia else ""
    jarvis_key = _jarvis_key(settings) if nvidia else ""
    configured = bool(nvidia_key or jarvis_key) if nvidia else bool(_provider_key(settings, nvidia=False))
    base_url: str | None
    error: str | None = None
    raw_base = _provider_base_url(settings, nvidia=nvidia)
    if nvidia and not nvidia_key and jarvis_key:
        raw_base = settings.jarvisai_base_url
    if nvidia and raw_base.startswith("https://"):
        base_url = raw_base.rstrip("/")
    else:
        try:
            base_url = normalize_anthropic_base_url(raw_base)
        except AnthropicConfigError as exc:
            base_url = None
            error = sanitize_error_message(exc, max_length=200)
            configured = False
    provider = (
        "nvidia" if nvidia_key else "jarvisai" if nvidia and jarvis_key else _provider_from_base_url(raw_base)
    )
    model = (
        settings.llm_model
        if nvidia_key
        else settings.jarvisai_model
        if nvidia and jarvis_key
        else settings.anthropic_model
    )
    fallback_configured = bool(jarvis_key and nvidia_key)
    fallback_model = settings.jarvisai_model if fallback_configured else None
    secondary_fallback_model = str(getattr(settings, "jarvisai_fallback_model", "") or "").strip()
    configured_fallback_models = list(
        dict.fromkeys(
            model_id for model_id in (settings.jarvisai_model, secondary_fallback_model) if model_id
        )
    )
    fallback_live = False
    live = False
    available_models: list[str] = []
    if configured and base_url is not None:
        try:
            client = _build_nvidia_client(settings) if nvidia_key else _build_jarvis_client(settings)
            if client is None and not nvidia:
                client = get_anthropic_client(settings)
            if client is None:
                raise AnthropicConfigError("No configured AI provider is available")
            models = await client.list_models()
            available_models = [
                model_id
                for item in models
                if (model_id := str(item.get("id") or item.get("name") or "").strip())
            ]
            live = model in available_models
            if not live:
                error = "Configured model is not present in the provider model list."
        except (AnthropicError, AppError) as exc:
            error = sanitize_error_message(exc, max_length=200)
    if fallback_configured:
        try:
            fallback_models = await _build_jarvis_client(settings).list_models()
            fallback_live = any(
                str(item.get("id") or item.get("name") or "") in configured_fallback_models
                for item in fallback_models
            )
        except AnthropicError as exc:
            if error is None:
                error = sanitize_error_message(exc, max_length=200)
    return MasStatusResponse(
        configured=configured,
        provider=provider,
        model=model,
        base_url=base_url,
        version="openai-compatible" if nvidia else settings.anthropic_version,
        max_tokens=max(settings.anthropic_max_tokens, 4096) if nvidia else settings.anthropic_max_tokens,
        live=live,
        available_models=available_models,
        fallback_provider="jarvisai" if fallback_configured else None,
        fallback_model=fallback_model,
        fallback_models=configured_fallback_models if fallback_configured else [],
        fallback_configured=fallback_configured,
        fallback_live=fallback_live,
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
    if "nvidia" in host:
        return "nvidia"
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
    nvidia = _is_nvidia_provider(settings)
    if nvidia and payload.model and payload.model not in NVIDIA_ALLOWED_MODELS:
        raise AppError(
            status_code=422,
            code="INVALID_MODEL",
            message="Model must be one of the NVIDIA models enabled for this site.",
        )
    try:
        return await service.run(
            payload,
            actor_id=UUID(actor.id),
            client=client,
            model=payload.model or _provider_model(settings, nvidia=nvidia),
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
            (
                "NVIDIA MAS is not configured: NVIDIA_API_KEY is missing."
                if _is_nvidia_provider(settings)
                else "MAS is not configured: ANTHROPIC_API_KEY is missing."
            ),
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
