"""Authentication & authorization dependencies (Wazuh Bridge Key + JWT RBAC)."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
from typing import Annotated

import jwt
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.errors import AppError

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash a password using scrypt with a random 16-byte salt."""
    salt = secrets.token_hex(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt.encode("utf-8"), n=16384, r=8, p=1)
    return f"scrypt${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored scrypt hash."""
    try:
        scheme, salt, expected_hex = stored_hash.split("$", 2)
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt.encode("utf-8"), n=16384, r=8, p=1)
    return hmac.compare_digest(dk.hex(), expected_hex)


def create_access_token(
    *, user_id: str, email: str, role: str, settings: Settings | None = None
) -> tuple[str, int]:
    """Issue a signed JWT access token and return (token, expires_in_seconds)."""
    cfg = settings or get_settings()
    expires_in = cfg.jwt_access_token_expire_minutes * 60
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
    }
    token = jwt.encode(payload, cfg.jwt_secret_key, algorithm=cfg.jwt_algorithm)
    return token, expires_in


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


async def verify_n8n_webhook(
    request: Request,
    x_n8n_signature: Annotated[str | None, Header(alias="X-N8N-Signature")] = None,
    x_sentinelx_webhook_key: Annotated[str | None, Header(alias="X-SentinelX-Webhook-Key")] = None,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)] = None,
    settings: Settings = Depends(get_settings),
) -> str:
    """Authenticate inbound n8n callbacks via HMAC-SHA256 signature or shared secret."""
    secret = settings.n8n_webhook_secret
    if not secret:
        raise AppError(
            status_code=401,
            code="UNAUTHORIZED",
            message="n8n webhook secret is not configured",
        )

    if x_n8n_signature is not None:
        raw_body = await request.body()
        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        provided = x_n8n_signature.removeprefix("sha256=").strip().lower()
        if not provided or not hmac.compare_digest(provided, expected):
            raise AppError(
                status_code=401,
                code="UNAUTHORIZED",
                message="Invalid X-N8N-Signature header",
            )
        return "signature"

    if x_sentinelx_webhook_key and hmac.compare_digest(x_sentinelx_webhook_key, secret):
        return "webhook_key"

    if credentials and credentials.credentials and hmac.compare_digest(
        credentials.credentials, secret
    ):
        return "bearer"

    raise AppError(
        status_code=401,
        code="UNAUTHORIZED",
        message="Invalid or missing n8n webhook authentication",
    )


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
