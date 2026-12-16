"""Account settings endpoints: profile, password, sessions, tokens, RBAC users, export."""

from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.security import CurrentUser, get_current_user, require_roles, resolve_client_ip
from app.schemas.auth import UserProfile
from app.schemas.settings import (
    AccountExportResponse,
    ApiTokenCreated,
    ApiTokenCreateRequest,
    ApiTokenListResponse,
    ChangePasswordRequest,
    ProfileUpdateRequest,
    RevokeOthersResponse,
    SessionListResponse,
    StatusResponse,
    UserAdminListResponse,
    UserAdminOut,
    UserCreateRequest,
    UserUpdateRequest,
)
from app.services.settings_service import SettingsService

router = APIRouter()


@router.patch("/profile", response_model=UserProfile)
async def update_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserProfile:
    """Update the authenticated user's display name and/or email."""
    return await SettingsService(db).update_profile(
        UUID(user.id), payload, ip_address=resolve_client_ip(request, settings)
    )


@router.post("/password", response_model=StatusResponse)
async def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StatusResponse:
    """Change password after verifying the current one; revoke other sessions."""
    return await SettingsService(db).change_password(
        UUID(user.id),
        payload,
        current_jti=user.jti,
        scheme=settings.password_hash_scheme,
        ip_address=resolve_client_ip(request, settings),
    )


@router.get("/sessions", response_model=SessionListResponse)
async def list_sessions(
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SessionListResponse:
    """List the authenticated user's login sessions."""
    return await SettingsService(db).list_sessions(UUID(user.id), current_jti=user.jti)


@router.post("/sessions/revoke-others", response_model=RevokeOthersResponse)
async def revoke_other_sessions(
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RevokeOthersResponse:
    """Revoke all sessions for this user except the current one."""
    return await SettingsService(db).revoke_other_sessions(
        UUID(user.id), current_jti=user.jti, ip_address=resolve_client_ip(request, settings)
    )


@router.delete("/sessions/{session_id}", response_model=StatusResponse)
async def revoke_session(
    session_id: UUID,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StatusResponse:
    """Revoke one of the authenticated user's sessions."""
    return await SettingsService(db).revoke_session(
        UUID(user.id), session_id, ip_address=resolve_client_ip(request, settings)
    )


@router.get("/tokens", response_model=ApiTokenListResponse)
async def list_api_tokens(
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ApiTokenListResponse:
    """List personal API tokens (prefix/metadata only, never the raw token)."""
    return await SettingsService(db).list_tokens(UUID(user.id))


@router.post("/tokens", response_model=ApiTokenCreated, status_code=201)
async def create_api_token(
    payload: ApiTokenCreateRequest,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ApiTokenCreated:
    """Create a personal API token (``sx_`` prefix); raw token is shown once."""
    return await SettingsService(db).create_token(
        UUID(user.id), payload, ip_address=resolve_client_ip(request, settings)
    )


@router.delete("/tokens/{token_id}", response_model=StatusResponse)
async def revoke_api_token(
    token_id: UUID,
    request: Request,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StatusResponse:
    """Revoke one of the authenticated user's API tokens by SHA-256 lookup key."""
    return await SettingsService(db).revoke_token(
        UUID(user.id), token_id, ip_address=resolve_client_ip(request, settings)
    )


@router.get("/export", response_model=AccountExportResponse)
async def export_account(
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> AccountExportResponse:
    """Export the authenticated user's account data, excluding passwords and token hashes."""
    return await SettingsService(db).export_account(UUID(user.id))


@router.get(
    "/users",
    response_model=UserAdminListResponse,
    dependencies=[Depends(require_roles("admin"))],
)
async def list_users(
    db: AsyncSession = Depends(get_db),
) -> UserAdminListResponse:
    """Admin-only user directory for RBAC management."""
    return await SettingsService(db).list_users()


@router.post(
    "/users",
    response_model=UserAdminOut,
    status_code=201,
    dependencies=[Depends(require_roles("admin"))],
)
async def create_user(
    payload: UserCreateRequest,
    request: Request,
    actor: CurrentUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserAdminOut:
    """Admin-only user creation with an explicit RBAC role."""
    return await SettingsService(db).create_user(
        payload,
        actor_id=UUID(actor.id),
        ip_address=resolve_client_ip(request, settings),
    )


@router.patch(
    "/users/{user_id}",
    response_model=UserAdminOut,
    dependencies=[Depends(require_roles("admin"))],
)
async def update_user(
    user_id: UUID,
    payload: UserUpdateRequest,
    request: Request,
    actor: CurrentUser = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserAdminOut:
    """Admin-only role/active/name update with self-lockout and last-admin guards."""
    return await SettingsService(db).update_user(
        user_id,
        payload,
        actor_id=UUID(actor.id),
        ip_address=resolve_client_ip(request, settings),
    )
