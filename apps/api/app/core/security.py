"""Authentication & authorization dependencies (Wazuh Bridge Key + JWT RBAC)."""

import hashlib
import hmac
import ipaddress
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import uuid4

import jwt
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.errors import AppError
from app.models.users import ApiToken, User, UserSession

try:  # Optional dependency: Argon2 is used only when installed and configured.
    from argon2 import PasswordHasher as _Argon2Hasher
    from argon2.exceptions import InvalidHashError as _Argon2InvalidHash
    from argon2.exceptions import VerificationError as _Argon2VerificationError
except Exception:  # pragma: no cover - depends on optional environment package
    _Argon2Hasher = None
    _Argon2InvalidHash = Exception
    _Argon2VerificationError = Exception

bearer_scheme = HTTPBearer(auto_error=False)


def _parse_ip(value: str) -> str | None:
    """Return a normalized IP string, or None when the value is malformed."""
    candidate = value.strip().strip('"').strip("'")
    if not candidate:
        return None
    if candidate.startswith("[") and "]" in candidate:
        candidate = candidate[1 : candidate.index("]")]
    elif candidate.count(":") == 1 and "." in candidate:
        host, _, port = candidate.rpartition(":")
        if port.isdigit():
            candidate = host
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return None


def resolve_client_ip(request: Request, settings: Settings | None = None) -> str:
    """Resolve the client IP without trusting spoofable forwarding headers by default.

    ``X-Forwarded-For`` is only consulted when ``TRUSTED_PROXY_ENABLED`` is true
    and the immediate peer address is listed in ``TRUSTED_PROXY_IPS``. In that
    case the leftmost valid non-trusted address is returned. Malformed or empty
    headers fall back to the direct peer address.
    """
    cfg = settings or get_settings()
    peer_raw = request.client.host if request.client else "unknown"
    peer = _parse_ip(peer_raw) or peer_raw
    if not cfg.trusted_proxy_enabled:
        return peer
    trusted = {
        parsed
        for item in cfg.trusted_proxy_ips.split(",")
        if (parsed := _parse_ip(item)) is not None
    }
    if peer not in trusted:
        return peer
    header = request.headers.get("x-forwarded-for", "")
    if not header.strip():
        return peer
    valid: list[str] = []
    for part in header.split(","):
        parsed = _parse_ip(part)
        if parsed is not None:
            valid.append(parsed)
    if not valid:
        return peer
    for candidate in valid:
        if candidate not in trusted:
            return candidate
    return valid[0]


def argon2_available() -> bool:
    """Return True when the optional argon2-cffi package can be imported."""
    return _Argon2Hasher is not None


def hash_password(password: str, scheme: str | None = None) -> str:
    """Hash a password with Argon2id when requested and available, else scrypt."""
    selected = (scheme or get_settings().password_hash_scheme or "scrypt").strip().casefold()
    if selected == "argon2" and _Argon2Hasher is not None:
        return _Argon2Hasher().hash(password)
    salt = secrets.token_hex(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt.encode("utf-8"), n=16384, r=8, p=1)
    return f"scrypt${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2 or scrypt hash."""
    if stored_hash.startswith("$argon2"):
        if _Argon2Hasher is None:
            return False
        try:
            return bool(_Argon2Hasher().verify(stored_hash, password))
        except (_Argon2InvalidHash, _Argon2VerificationError):
            return False
    try:
        scheme, salt, expected_hex = stored_hash.split("$", 2)
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt.encode("utf-8"), n=16384, r=8, p=1)
    return hmac.compare_digest(dk.hex(), expected_hex)


def create_access_token(
    *,
    user_id: str,
    email: str,
    role: str,
    settings: Settings | None = None,
    jti: str | None = None,
) -> tuple[str, int]:
    """Issue a signed JWT access token and return (token, expires_in_seconds)."""
    cfg = settings or get_settings()
    expires_in = cfg.jwt_access_token_expire_minutes * 60
    now = datetime.now(UTC)
    payload = {
        "sub": user_id,
        "email": email,
        "role": role,
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
        "jti": jti or uuid4().hex,
    }
    token = jwt.encode(payload, cfg.jwt_secret_key, algorithm=cfg.jwt_algorithm)
    return token, expires_in


class CurrentUser(BaseModel):
    """Authenticated user identity extracted from JWT."""

    id: str
    email: str
    role: str
    jti: str | None = None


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


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    settings: Settings = Depends(get_settings),
    db: AsyncSession = Depends(get_db),
) -> CurrentUser:
    """Decode and validate JWT bearer token, enforcing server-side revocation when ``jti`` exists."""
    if credentials is None or not credentials.credentials:
        raise AppError(
            status_code=401,
            code="UNAUTHORIZED",
            message="Missing bearer authentication token",
        )
    raw_token = credentials.credentials
    if raw_token.startswith("sx_"):
        token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        token_row = (
            await db.execute(select(ApiToken).where(ApiToken.token_hash == token_hash))
        ).scalar_one_or_none()
        now = datetime.now(UTC)
        if token_row is None or token_row.revoked_at is not None:
            raise AppError(
                status_code=401,
                code="UNAUTHORIZED",
                message="Invalid or revoked API token",
            )
        if token_row.expires_at is not None:
            expires_at = token_row.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            if expires_at <= now:
                raise AppError(
                    status_code=401,
                    code="UNAUTHORIZED",
                    message="API token has expired",
                )
        owner = (
            await db.execute(select(User).where(User.id == token_row.user_id))
        ).scalar_one_or_none()
        if owner is None or not owner.is_active:
            raise AppError(
                status_code=401,
                code="UNAUTHORIZED",
                message="User account is inactive",
            )
        token_row.last_used_at = now
        await db.commit()
        return CurrentUser(
            id=str(owner.id),
            email=str(owner.email),
            role=str(owner.role),
            jti=None,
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
    jti = payload.get("jti")
    if jti:
        session_row = (
            await db.execute(select(UserSession).where(UserSession.jti == str(jti)))
        ).scalar_one_or_none()
        now = datetime.now(UTC)
        if session_row is None or session_row.revoked_at is not None:
            raise AppError(
                status_code=401,
                code="UNAUTHORIZED",
                message="Session has been revoked",
            )
        expires = session_row.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        if expires <= now:
            raise AppError(
                status_code=401,
                code="UNAUTHORIZED",
                message="Session has expired",
            )
        owner = (
            await db.execute(select(User).where(User.id == session_row.user_id))
        ).scalar_one_or_none()
        if owner is None or not owner.is_active:
            raise AppError(
                status_code=401,
                code="UNAUTHORIZED",
                message="User account is inactive",
            )
        return CurrentUser(
            id=str(session_row.user_id),
            email=str(owner.email),
            role=str(owner.role),
            jti=str(jti),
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
