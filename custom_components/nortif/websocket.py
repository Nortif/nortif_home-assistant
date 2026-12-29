"""What the antenna card needs besides entity states: the Drives, their rotators, presets and station position."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .coordinator import DriveData, NortifStationCoordinator, StationData
from .presets import preset_labels


def _drives(hass: HomeAssistant) -> list[tuple[str, NortifStationCoordinator, DriveData]]:
    """(config entry ID, coordinator, Drive) of every loaded Drive."""
    found = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is not ConfigEntryState.LOADED:
            continue
        for coordinator in entry.runtime_data.stations.values():
            if coordinator.data is None:
                continue
            found.extend((entry.entry_id, coordinator, drive) for drive in coordinator.data.drives.values())
    return found


def _entity(registry: er.EntityRegistry, platform: Platform, unique_id: str) -> str | None:
    return registry.async_get_entity_id(platform, DOMAIN, unique_id)


def _rotator(registry: er.EntityRegistry, drive: DriveData, rotator: dict[str, Any]) -> dict[str, Any]:
    ch = rotator["ch"]
    limits = rotator.get("limits") if isinstance(rotator.get("limits"), dict) else {}
    return {
        "ch": ch,
        "role": rotator.get("role"),
        "name": rotator.get("name"),
        "bidirectional": rotator.get("bidirectional") is True,
        "limits": {k: limits[k] for k in ("ccw_deg", "cw_deg") if isinstance(limits.get(k), int | float)},
        "entities": {
            kind: _entity(registry, Platform.SENSOR, f"{drive.id}_ch{ch}_{kind}")
            for kind in ("position", "state", "target")
        },
    }


def _station(station: StationData) -> dict[str, Any]:
    position = None
    if isinstance(station.latitude, int | float) and isinstance(station.longitude, int | float):
        position = {"latitude": station.latitude, "longitude": station.longitude}
    return {"name": station.name, "callsign": station.callsign, "position": position}


@websocket_api.websocket_command({vol.Required("type"): "nortif/drives"})
@callback
def ws_drives(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """List the Drives: device ID, name and station, for the card editor."""
    devices = dr.async_get(hass)
    result = []
    for entry_id, coordinator, drive in _drives(hass):
        device = devices.async_get_device_by_identifier((DOMAIN, drive.id), entry_id)
        if device is not None:
            result.append({"device_id": device.id, "name": drive.title, "station": coordinator.data.name})
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command({vol.Required("type"): "nortif/drive", vol.Required("device_id"): str})
@callback
def ws_drive(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """One Drive: rotators with their entities, presets, the station's name and position."""
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    for entry_id, coordinator, drive in _drives(hass):
        device = devices.async_get_device_by_identifier((DOMAIN, drive.id), entry_id)
        if device is None or device.id != msg["device_id"]:
            continue
        connection.send_result(
            msg["id"],
            {
                "device_id": device.id,
                "name": drive.title,
                "station": _station(coordinator.data),
                "rotators": [_rotator(entities, drive, r) for r in drive.rotators() if isinstance(r.get("ch"), int)],
                "presets": [{"id": pid, "label": label} for pid, label in preset_labels(drive).items()],
                "entities": {
                    "online": _entity(entities, Platform.BINARY_SENSOR, f"{drive.id}_online"),
                    "preset": _entity(entities, Platform.SELECT, f"{drive.id}_preset"),
                    "stop": _entity(entities, Platform.BUTTON, f"{drive.id}_stop"),
                },
            },
        )
        return
    connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Not a Nortif Drive")


@callback
def async_setup_websocket(hass: HomeAssistant) -> None:
    """Register the card's commands."""
    websocket_api.async_register_command(hass, ws_drives)
    websocket_api.async_register_command(hass, ws_drive)
