"""Authentication & authorization dependencies (Wazuh Bridge Key + JWT RBAC)."""

import hmac
from typing import Annotated

import jwt
from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.errors import AppError

bearer_scheme = HTTPBearer(auto_error=False)


class CurrentUser(BaseModel):
    """Authenticated user identity extracted from JWT."""

    id: str
    email: str
    role: str


def verify_wazuh_api_key(
    x_wazuh_api_key: Annotated[str | None, Header(alias="X-Wazuh-API-Key")] = None,
    settings: Settings = Depends(get_settings),
) -> str:
    """Verify the shared secret sent by the Wazuh integration bridge."""
    if not x_wazuh_api_key or not hmac.compare_digest(
        x_wazuh_api_key, settings.wazuh_ingest_api_key
    ):
        raise AppError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Invalid or missing X-Wazuh-API-Key header",
        )
    return x_wazuh_api_key


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    settings: Settings = Depends(get_settings),
) -> CurrentUser:
    """Decode and validate JWT bearer token."""
    if credentials is None or not credentials.credentials:
        raise AppError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Missing bearer authentication token",
        )
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
    except jwt.PyJWTError as exc:
        raise AppError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Invalid or expired authentication token",
        ) from exc

    user_id = payload.get("sub")
    email = payload.get("email", "")
    role = payload.get("role", "viewer")
    if not user_id or role not in {"admin", "analyst", "viewer"}:
        raise AppError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Malformed token claims",
        )
    return CurrentUser(id=str(user_id), email=str(email), role=str(role))


def require_roles(*allowed_roles: str):
    """Dependency factory enforcing RBAC roles."""

    def _checker(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        if user.role not in allowed_roles:
            raise AppError(
                status_code=403,
                code="FORBIDDEN",
                message=f"Role '{user.role}' is not permitted for this operation",
            )
        return user

    return _checker
