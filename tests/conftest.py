"""Shared test setup."""

from __future__ import annotations

from collections.abc import AsyncIterator

import pytest

from .fake_control import FakeControl


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load custom_components/nortif in every test."""


@pytest.fixture
async def fake(monkeypatch: pytest.MonkeyPatch, socket_enabled: None) -> AsyncIterator[FakeControl]:
    """A fake Nortif Control; the integration talks to it through NORTIF_API_URL (development override)."""
    control = await FakeControl.start()
    monkeypatch.setenv("NORTIF_API_URL", control.url)
    try:
        yield control
    finally:
        await control.close()
