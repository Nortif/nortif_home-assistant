"""Nortif antenna rotators in Home Assistant, through the Nortif Control API."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import NortifClient
from .card import async_register_card
from .config_flow import user_agent
from .const import CONF_STATIONS, CONF_TOKEN, DOMAIN
from .coordinator import NortifConfigEntry, NortifRuntimeData, NortifStationCoordinator
from .services import async_setup_services
from .websocket import async_setup_websocket

# Set up from the UI only (Settings > Devices & services), never from configuration.yaml.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SELECT, Platform.SENSOR]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions, the card's commands and the card."""
    async_setup_services(hass)
    async_setup_websocket(hass)
    await async_register_card(hass)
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


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: NortifConfigEntry, device: dr.DeviceEntry
) -> bool:
    """A device can be removed once its Drive is no longer in any chosen station."""
    return not any(
        ident in coordinator.data.drives
        for domain, ident in device.identifiers
        if domain == DOMAIN
        for coordinator in entry.runtime_data.stations.values()
    )
