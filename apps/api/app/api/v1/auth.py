"""Authentication endpoints (/auth/login, /auth/logout, /auth/me)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.rate_limit import get_limiter
from app.core.security import (
    CurrentUser,
    create_access_token,
    get_current_user,
    resolve_client_ip,
    verify_password,
)
from app.models.users import User, UserSession
from app.schemas.auth import LoginRequest, LoginResponse, LogoutResponse, UserProfile
from app.schemas.settings import ChangePasswordRequest, ProfileUpdateRequest, StatusResponse
from app.services.settings_service import SettingsService

router = APIRouter()


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LoginResponse:
    """Authenticate user credentials and issue a JWT bearer token bound to a session."""
    email = payload.email.strip().lower()
    ip = resolve_client_ip(request, settings)
    failure_key = f"login:{ip}:{email}:{settings.login_rate_limit_window_seconds}"
    limiter = get_limiter(request)
    if settings.rate_limit_enabled:
        failures = limiter.count(
            failure_key, window_seconds=settings.login_rate_limit_window_seconds
        )
        if failures >= settings.login_rate_limit_attempts:
            raise AppError(
                status_code=429,
                code="RATE_LIMITED",
                message="Too many failed login attempts. Please retry later.",
                details=[{"retry_after_seconds": settings.login_rate_limit_window_seconds}],
            )

    stmt = select(User).where(User.email == email)
    user = (await db.execute(stmt)).scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
        if settings.rate_limit_enabled:
            limiter.hit(
                failure_key,
                limit=settings.login_rate_limit_attempts,
                window_seconds=settings.login_rate_limit_window_seconds,
            )
        raise AppError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Invalid email or password",
        )
    if not user.is_active:
        raise AppError(
            status_code=403,
            code="FORBIDDEN",
            message="User account is inactive",
        )

    limiter.reset(failure_key)
    now = datetime.now(UTC)
    jti = uuid4().hex
    token, expires_in = create_access_token(
        user_id=str(user.id),
        email=user.email,
        role=user.role,
        settings=settings,
        jti=jti,
    )
    user_agent = request.headers.get("user-agent", "")[:512] or None
    db.add(
        UserSession(
            user_id=user.id,
            jti=jti,
            issued_at=now,
            expires_at=now + timedelta(seconds=expires_in),
            ip_address=ip,
            user_agent=user_agent,
        )
    )
    await db.commit()
    return LoginResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserProfile.model_validate(user),
    )


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LogoutResponse:
    """Revoke the current session (JWT ``jti``) so the token can no longer be used."""
    if current_user.jti:
        session_row = (
            await db.execute(select(UserSession).where(UserSession.jti == current_user.jti))
        ).scalar_one_or_none()
        if session_row is not None and session_row.revoked_at is None:
            session_row.revoked_at = datetime.now(UTC)
            await db.commit()
    return LogoutResponse(status="logged_out")


@router.get("/me", response_model=UserProfile)
async def get_me(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfile:
    """Return the authenticated user's profile."""
    stmt = select(User).where(User.id == UUID(current_user.id))
    user = (await db.execute(stmt)).scalar_one_or_none()
    if user is None:
        raise AppError(status_code=404, code="NOT_FOUND", message="User not found")
    return UserProfile.model_validate(user)


@router.patch("/me", response_model=UserProfile)
async def update_me(
    payload: ProfileUpdateRequest,
    request: Request,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserProfile:
    """Alias for PATCH /settings/profile: update the authenticated profile."""
    return await SettingsService(db).update_profile(
        UUID(current_user.id),
        payload,
        ip_address=resolve_client_ip(request, settings),
    )


@router.post("/change-password", response_model=StatusResponse)
async def change_password_alias(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StatusResponse:
    """Alias for POST /settings/password: change password and revoke other sessions."""
    return await SettingsService(db).change_password(
        UUID(current_user.id),
        payload,
        current_jti=current_user.jti,
        scheme=settings.password_hash_scheme,
        ip_address=resolve_client_ip(request, settings),
    )
