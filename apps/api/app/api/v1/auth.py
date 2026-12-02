"""Authentication endpoints (/auth/login, /auth/me)."""

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import (
    CurrentUser,
    create_access_token,
    get_current_user,
    verify_password,
)
from app.models.users import User
from app.schemas.auth import LoginRequest, LoginResponse, UserProfile

router = APIRouter()


@router.post("/login", response_model=LoginResponse)
async def login(
    payload: LoginRequest,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LoginResponse:
    """Authenticate user credentials and issue a JWT bearer token."""
    stmt = select(User).where(User.email == payload.email.strip().lower())
    user = (await db.execute(stmt)).scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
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

    token, expires_in = create_access_token(
        user_id=str(user.id),
        email=user.email,
        role=user.role,
        settings=settings,
    )
    return LoginResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserProfile.model_validate(user),
    )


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
