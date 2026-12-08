"""Idempotent demo user seeding for development environments only."""

import logging
from uuid import UUID

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models.users import User

logger = logging.getLogger(__name__)

DEMO_SEED_ENVIRONMENTS = {"development", "local", "test"}

DEMO_USERS = [
    (
        UUID("00000000-0000-0000-0000-000000000001"),
        "admin@sentinelx.local",
        "Abdullah Hammad (Admin)",
        "admin",
    ),
    (
        UUID("00000000-0000-0000-0000-000000000002"),
        "analyst@sentinelx.local",
        "SOC Analyst",
        "analyst",
    ),
    (
        UUID("00000000-0000-0000-0000-000000000003"),
        "viewer@sentinelx.local",
        "SOC Viewer",
        "viewer",
    ),
]


async def ensure_demo_users() -> None:
    """Seed default demo accounts if they do not exist yet."""
    settings = get_settings()
    if not settings.seed_demo_users:
        return
    if settings.app_env.strip().casefold() not in DEMO_SEED_ENVIRONMENTS:
        logger.warning(
            "Demo user seeding skipped: APP_ENV=%s is not allowed",
            settings.app_env,
        )
        return

    try:
        async with AsyncSessionLocal() as session:
            for user_id, email, full_name, role in DEMO_USERS:
                existing = (
                    await session.execute(select(User).where(User.email == email))
                ).scalar_one_or_none()
                if existing is None:
                    session.add(
                        User(
                            id=user_id,
                            email=email,
                            full_name=full_name,
                            password_hash=hash_password("SentinelX123!"),
                            role=role,
                            is_active=True,
                        )
                    )
            await session.commit()
    except Exception as exc:
        logger.warning("Skipping demo user seed on startup: %s", exc)
