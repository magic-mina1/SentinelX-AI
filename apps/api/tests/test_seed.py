"""Demo users must never be seeded outside development environments."""

import asyncio
from types import SimpleNamespace

import pytest

from app.core import seed


@pytest.mark.parametrize("environment", ["production", "staging", "qa", ""])
def test_demo_seed_skipped_outside_allowed_environments(monkeypatch, environment):
    opened = []

    def fake_session():
        opened.append(True)
        raise RuntimeError("database must not be touched")

    monkeypatch.setattr(
        seed,
        "get_settings",
        lambda: SimpleNamespace(
            seed_demo_users=True,
            app_env=environment,
        ),
    )
    monkeypatch.setattr(seed, "AsyncSessionLocal", fake_session)

    asyncio.run(seed.ensure_demo_users())

    assert opened == []
