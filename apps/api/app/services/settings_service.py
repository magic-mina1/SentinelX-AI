"""Account settings: profile, password, sessions, API tokens, RBAC users, export, audit."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.security import hash_password, verify_password
from app.models.investigations import AuditLog
from app.models.notifications import Notification, NotificationPreference
from app.models.users import ApiToken, User, UserSession
from app.schemas.auth import UserProfile
from app.schemas.notifications import NotificationPreferenceOut
from app.schemas.settings import (
    AccountExportResponse,
    ApiTokenCreated,
    ApiTokenCreateRequest,
    ApiTokenListResponse,
    ApiTokenOut,
    AuditLogListResponse,
    AuditLogOut,
    ChangePasswordRequest,
    ProfileUpdateRequest,
    RevokeOthersResponse,
    SessionListResponse,
    SessionOut,
    StatusResponse,
    UserAdminListResponse,
    UserAdminOut,
    UserCreateRequest,
    UserUpdateRequest,
)

TOKEN_PREFIX = "sx_"


def utcnow() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def hash_api_token(raw_token: str) -> str:
    """Return the SHA-256 hex digest used to look up API tokens."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class SettingsService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def _user(self, user_id: UUID) -> User:
        user = (await self.db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
        if user is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="User not found")
        return user

    def _audit(
        self,
        actor_id: UUID | None,
        action: str,
        resource_type: str,
        resource_id: UUID | None = None,
        details: dict | None = None,
        ip_address: str | None = None,
    ) -> None:
        self.db.add(
            AuditLog(
                actor_id=actor_id,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                details=details or {},
                ip_address=ip_address,
            )
        )

    async def update_profile(
        self, user_id: UUID, payload: ProfileUpdateRequest, *, ip_address: str | None = None
    ) -> UserProfile:
        user = await self._user(user_id)
        if payload.email is not None and payload.email != user.email:
            existing = (
                await self.db.execute(
                    select(User).where(func.lower(User.email) == payload.email.lower(), User.id != user_id)
                )
            ).scalar_one_or_none()
            if existing is not None:
                raise AppError(
                    status_code=409,
                    code="CONFLICT",
                    message="Email address is already in use",
                )
            user.email = payload.email
        if payload.full_name is not None:
            user.full_name = payload.full_name
        user.updated_at = utcnow()
        self._audit(
            user_id,
            "settings.profile_updated",
            "user",
            user_id,
            {"fields": [f for f in ("email", "full_name") if getattr(payload, f) is not None]},
            ip_address,
        )
        await self.db.commit()
        await self.db.refresh(user)
        return UserProfile.model_validate(user)

    async def change_password(
        self,
        user_id: UUID,
        payload: ChangePasswordRequest,
        *,
        current_jti: str | None = None,
        scheme: str | None = None,
        ip_address: str | None = None,
    ) -> StatusResponse:
        user = await self._user(user_id)
        if not verify_password(payload.current_password, user.password_hash):
            raise AppError(
                status_code=400,
                code="INVALID_PASSWORD",
                message="Current password is incorrect",
            )
        if payload.new_password == payload.current_password:
            raise AppError(
                status_code=400,
                code="PASSWORD_REUSE",
                message="New password must differ from the current password",
            )
        user.password_hash = hash_password(payload.new_password, scheme=scheme)
        user.updated_at = utcnow()
        now = utcnow()
        sessions = (
            (
                await self.db.execute(
                    select(UserSession).where(
                        UserSession.user_id == user_id,
                        UserSession.revoked_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        revoked = 0
        for session_row in sessions:
            if current_jti is not None and session_row.jti == current_jti:
                continue
            session_row.revoked_at = now
            revoked += 1
        self._audit(
            user_id,
            "settings.password_changed",
            "user",
            user_id,
            {"other_sessions_revoked": revoked},
            ip_address,
        )
        await self.db.commit()
        return StatusResponse(status="password_changed")

    async def list_sessions(self, user_id: UUID, *, current_jti: str | None = None) -> SessionListResponse:
        rows = (
            (
                await self.db.execute(
                    select(UserSession)
                    .where(UserSession.user_id == user_id)
                    .order_by(UserSession.issued_at.desc())
                )
            )
            .scalars()
            .all()
        )
        items = [
            SessionOut.model_validate(row).model_copy(
                update={"current": bool(current_jti and row.jti == current_jti)}
            )
            for row in rows
        ]
        return SessionListResponse(items=items, total=len(items))

    async def revoke_session(
        self,
        user_id: UUID,
        session_id: UUID,
        *,
        ip_address: str | None = None,
    ) -> StatusResponse:
        row = (
            await self.db.execute(
                select(UserSession).where(UserSession.id == session_id, UserSession.user_id == user_id)
            )
        ).scalar_one_or_none()
        if row is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="Session not found")
        if row.revoked_at is None:
            row.revoked_at = utcnow()
            self._audit(
                user_id,
                "settings.session_revoked",
                "user_session",
                row.id,
                {},
                ip_address,
            )
            await self.db.commit()
        return StatusResponse(status="session_revoked")

    async def revoke_other_sessions(
        self,
        user_id: UUID,
        *,
        current_jti: str | None = None,
        ip_address: str | None = None,
    ) -> RevokeOthersResponse:
        rows = (
            (
                await self.db.execute(
                    select(UserSession).where(
                        UserSession.user_id == user_id,
                        UserSession.revoked_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        now = utcnow()
        revoked = 0
        for row in rows:
            if current_jti is not None and row.jti == current_jti:
                continue
            row.revoked_at = now
            revoked += 1
        self._audit(
            user_id,
            "settings.other_sessions_revoked",
            "user",
            user_id,
            {"revoked": revoked},
            ip_address,
        )
        await self.db.commit()
        return RevokeOthersResponse(revoked=revoked)

    async def list_tokens(self, user_id: UUID) -> ApiTokenListResponse:
        rows = (
            (
                await self.db.execute(
                    select(ApiToken).where(ApiToken.user_id == user_id).order_by(ApiToken.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return ApiTokenListResponse(
            items=[ApiTokenOut.model_validate(row) for row in rows],
            total=len(rows),
        )

    async def create_token(
        self,
        user_id: UUID,
        payload: ApiTokenCreateRequest,
        *,
        ip_address: str | None = None,
    ) -> ApiTokenCreated:
        await self._user(user_id)
        raw = TOKEN_PREFIX + secrets.token_urlsafe(32)
        row = ApiToken(
            user_id=user_id,
            name=payload.name,
            prefix=raw[:12],
            token_hash=hash_api_token(raw),
            expires_at=(
                utcnow() + timedelta(days=payload.expires_in_days)
                if payload.expires_in_days is not None
                else None
            ),
        )
        self.db.add(row)
        await self.db.flush()
        self._audit(
            user_id,
            "settings.api_token_created",
            "api_token",
            row.id,
            {"name": row.name, "prefix": row.prefix},
            ip_address,
        )
        await self.db.commit()
        await self.db.refresh(row)
        base = ApiTokenOut.model_validate(row)
        return ApiTokenCreated(**base.model_dump(), token=raw)

    async def revoke_token(
        self, user_id: UUID, token_id: UUID, *, ip_address: str | None = None
    ) -> StatusResponse:
        row = (
            await self.db.execute(
                select(ApiToken).where(ApiToken.id == token_id, ApiToken.user_id == user_id)
            )
        ).scalar_one_or_none()
        if row is None:
            raise AppError(status_code=404, code="NOT_FOUND", message="API token not found")
        if row.revoked_at is None:
            row.revoked_at = utcnow()
            self._audit(
                user_id,
                "settings.api_token_revoked",
                "api_token",
                row.id,
                {"name": row.name},
                ip_address,
            )
            await self.db.commit()
        return StatusResponse(status="token_revoked")

    async def list_users(self) -> UserAdminListResponse:
        rows = (await self.db.execute(select(User).order_by(User.created_at.asc()))).scalars().all()
        return UserAdminListResponse(
            items=[UserAdminOut.model_validate(row) for row in rows],
            total=len(rows),
        )

    async def create_user(
        self, payload: UserCreateRequest, *, actor_id: UUID, ip_address: str | None = None
    ) -> UserAdminOut:
        existing = (
            await self.db.execute(select(User).where(func.lower(User.email) == payload.email.lower()))
        ).scalar_one_or_none()
        if existing is not None:
            raise AppError(status_code=409, code="CONFLICT", message="Email address is already in use")
        user = User(
            email=payload.email,
            full_name=payload.full_name,
            password_hash=hash_password(payload.password),
            role=payload.role,
            is_active=True,
        )
        self.db.add(user)
        await self.db.flush()
        self._audit(
            actor_id,
            "settings.user_created",
            "user",
            user.id,
            {"email": user.email, "role": user.role},
            ip_address,
        )
        await self.db.commit()
        await self.db.refresh(user)
        return UserAdminOut.model_validate(user)

    async def update_user(
        self,
        target_id: UUID,
        payload: UserUpdateRequest,
        *,
        actor_id: UUID,
        ip_address: str | None = None,
    ) -> UserAdminOut:
        target = await self._user(target_id)
        if target.id == actor_id:
            if payload.is_active is False:
                raise AppError(
                    status_code=400,
                    code="SELF_LOCKOUT",
                    message="You cannot deactivate your own account",
                )
            if payload.role is not None and payload.role != target.role:
                raise AppError(
                    status_code=400,
                    code="SELF_LOCKOUT",
                    message="You cannot change your own role",
                )
        removing_admin = target.role == "admin" and (
            (payload.role is not None and payload.role != "admin") or payload.is_active is False
        )
        if removing_admin:
            active_admins = int(
                (
                    await self.db.execute(
                        select(func.count())
                        .select_from(User)
                        .where(User.role == "admin", User.is_active.is_(True))
                    )
                ).scalar_one()
            )
            if active_admins <= 1:
                raise AppError(
                    status_code=400,
                    code="LAST_ADMIN",
                    message="At least one active administrator must remain",
                )
        changes: dict[str, object] = {}
        if payload.full_name is not None:
            target.full_name = " ".join(payload.full_name.split())
            changes["full_name"] = target.full_name
        if payload.role is not None:
            target.role = payload.role
            changes["role"] = target.role
        if payload.is_active is not None:
            target.is_active = payload.is_active
            changes["is_active"] = target.is_active
        target.updated_at = utcnow()
        self._audit(
            actor_id,
            "settings.user_updated",
            "user",
            target.id,
            changes,
            ip_address,
        )
        await self.db.commit()
        await self.db.refresh(target)
        return UserAdminOut.model_validate(target)

    async def export_account(self, user_id: UUID) -> AccountExportResponse:
        user = await self._user(user_id)
        sessions = (await self.list_sessions(user_id)).items
        tokens = (await self.list_tokens(user_id)).items
        pref = (
            await self.db.execute(
                select(NotificationPreference).where(NotificationPreference.user_id == user_id)
            )
        ).scalar_one_or_none()
        pref_out = (
            NotificationPreferenceOut.model_validate(pref).model_dump(mode="json")
            if pref is not None
            else {
                "in_app_enabled": True,
                "incident_alerts": True,
                "approval_alerts": True,
                "report_ready": True,
            }
        )
        notifications = (
            (
                await self.db.execute(
                    select(Notification)
                    .where(Notification.user_id == user_id)
                    .order_by(Notification.created_at.desc())
                    .limit(200)
                )
            )
            .scalars()
            .all()
        )
        audits = (
            (
                await self.db.execute(
                    select(AuditLog)
                    .where(AuditLog.actor_id == user_id)
                    .order_by(AuditLog.created_at.desc())
                    .limit(200)
                )
            )
            .scalars()
            .all()
        )
        return AccountExportResponse(
            exported_at=utcnow(),
            user=UserAdminOut.model_validate(user),
            sessions=sessions,
            api_tokens=tokens,
            notification_preferences=pref_out,
            notifications=[
                {
                    "id": str(item.id),
                    "type": item.type,
                    "severity": item.severity,
                    "title": item.title,
                    "message": item.message,
                    "is_read": item.is_read,
                    "created_at": _as_utc(item.created_at).isoformat(),
                }
                for item in notifications
            ],
            audit_logs=[
                {
                    "id": str(item.id),
                    "action": item.action,
                    "resource_type": item.resource_type,
                    "resource_id": str(item.resource_id) if item.resource_id else None,
                    "details": item.details,
                    "ip_address": item.ip_address,
                    "created_at": _as_utc(item.created_at).isoformat(),
                }
                for item in audits
            ],
        )

    async def list_audit_logs(
        self,
        *,
        action: str | None = None,
        resource_type: str | None = None,
        actor_id: UUID | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> AuditLogListResponse:
        base = select(AuditLog)
        if action:
            base = base.where(AuditLog.action == action)
        if resource_type:
            base = base.where(AuditLog.resource_type == resource_type)
        if actor_id:
            base = base.where(AuditLog.actor_id == actor_id)
        total = int((await self.db.execute(select(func.count()).select_from(base.subquery()))).scalar_one())
        rows = (
            (
                await self.db.execute(
                    base.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).offset(offset).limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return AuditLogListResponse(
            items=[AuditLogOut.model_validate(row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )
