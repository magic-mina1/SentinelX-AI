"""Deployed environments must not run on SQLite."""

import pytest

from app.core.config import Settings

SECRET = "x" * 40


def _settings(**overrides):
    base = dict(
        app_env="staging",
        jwt_secret_key=SECRET,
        wazuh_ingest_api_key=SECRET,
        database_url="postgresql+asyncpg://user:pw@db.example/neon",
    )
    base.update(overrides)
    return Settings(_env_file=None, **base)


def test_staging_rejects_sqlite_without_echoing_the_url() -> None:
    with pytest.raises(ValueError) as exc:
        _settings(database_url="sqlite+aiosqlite:///./leak-me.db")
    assert "PostgreSQL" in str(exc.value)
    assert "leak-me" not in str(exc.value)


def test_staging_accepts_postgres() -> None:
    assert _settings().database_url.startswith("postgresql")


def test_development_still_allows_sqlite() -> None:
    assert _settings(app_env="development", database_url="sqlite+aiosqlite:///./dev.db")