"""The integration loads in Home Assistant."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.nortif.const import DOMAIN


async def test_setup(hass: HomeAssistant) -> None:
    """The integration sets up without configuration."""
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()
    assert DOMAIN in hass.config.components
