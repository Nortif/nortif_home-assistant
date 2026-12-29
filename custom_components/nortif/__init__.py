"""Nortif antenna rotators in Home Assistant, through the Nortif Control API."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import NortifClient
from .config_flow import user_agent
from .const import CONF_STATIONS, CONF_TOKEN, DOMAIN
from .coordinator import NortifStationCoordinator

# Set up from the UI only (Settings > Devices & services), never from configuration.yaml.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = []


@dataclass(slots=True)
class NortifRuntimeData:
    """What one config entry holds while it is loaded."""

    client: NortifClient
    stations: dict[str, NortifStationCoordinator]


type NortifConfigEntry = ConfigEntry[NortifRuntimeData]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the integration."""
    return True


async def async_setup_entry(hass: HomeAssistant, entry: NortifConfigEntry) -> bool:
    """Load the chosen stations and open their live streams."""
    client = NortifClient(async_get_clientsession(hass), entry.data[CONF_TOKEN], user_agent=user_agent())
    stations: dict[str, NortifStationCoordinator] = {}
    for station_id in entry.data.get(CONF_STATIONS, []):
        coordinator = NortifStationCoordinator(hass, entry, client, station_id)
        try:
            await coordinator.async_config_entry_first_refresh()
        except ConfigEntryAuthFailed, ConfigEntryNotReady:
            for done in stations.values():
                await done.async_shutdown()
            raise
        stations[station_id] = coordinator
    entry.runtime_data = NortifRuntimeData(client=client, stations=stations)
    for coordinator in stations.values():
        coordinator.start_stream()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: NortifConfigEntry) -> bool:
    """Close the live streams."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        for coordinator in entry.runtime_data.stations.values():
            await coordinator.async_shutdown()
    return unloaded


async def _async_reload(hass: HomeAssistant, entry: NortifConfigEntry) -> None:
    """Stations changed in the options: load again."""
    await hass.config_entries.async_reload(entry.entry_id)
