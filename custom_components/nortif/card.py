"""Serves the antenna card and loads it on every dashboard, so users never add a resource by hand."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

URL_BASE = "/nortif_static"
CARD_FILE = "nortif-card.js"
CARD_DIR = Path(__file__).parent / "frontend"


async def async_register_card(hass: HomeAssistant) -> None:
    """Serve frontend/nortif-card.js at /nortif_static and add it to the dashboards (the version busts caches)."""
    if "frontend" not in hass.config.components or hass.http is None:
        return
    if not await hass.async_add_executor_job((CARD_DIR / CARD_FILE).is_file):
        _LOGGER.warning("The Nortif antenna card is missing from this installation; install a release of Nortif")
        return
    await hass.http.async_register_static_paths([StaticPathConfig(URL_BASE, str(CARD_DIR), cache_headers=False)])
    integration = await async_get_integration(hass, DOMAIN)
    add_extra_js_url(hass, f"{URL_BASE}/{CARD_FILE}?v={integration.version}")
