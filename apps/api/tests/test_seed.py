"""Demo users must never be seeded outside development environments."""

import asyncio
from types import SimpleNamespace

from app.core import seed


def test_demo_seed_skipped_in_production(monkeypatch):
    opened: list[bool] = []

    def fake_session():
        opened.append(True)
        raise RuntimeError("database must not be touched")

    monkeypatch.setattr(
        seed, "get_settings",
        lambda: SimpleNamespace(seed_demo_users=True, app_env="production"),
    )
    monkeypatch.setattr(seed, "AsyncSessionLocal", fake_session)

    asyncio.run(seed.ensure_demo_users())

    assert opened == []