"""Helpers shared by the tests."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nortif.const import CONF_STATIONS, CONF_TOKEN, DOMAIN

from .fake_control import STATION, TOKEN


async def until(check: Callable[[], bool], timeout: float = 5.0) -> None:
    """Wait until `check` is true."""
    async with asyncio.timeout(timeout):
        while not check():
            await asyncio.sleep(0.02)


async def setup_entry(hass: HomeAssistant, token: str = TOKEN) -> MockConfigEntry:
    """Add and load a config entry for the fake station."""
    entry = MockConfigEntry(domain=DOMAIN, title="Alex", data={CONF_TOKEN: token, CONF_STATIONS: [STATION]})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
