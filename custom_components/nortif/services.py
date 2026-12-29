"""Actions: rotate, go to a preset, stop and clear a fault, for one Drive."""

from __future__ import annotations

import math

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr

from .commands import DriveCommander
from .const import DOMAIN
from .presets import find_preset

SERVICE_ROTATE = "rotate"
SERVICE_GOTO_PRESET = "goto_preset"
SERVICE_STOP = "stop"
SERVICE_CLEAR_FAULT = "clear_fault"

ATTR_AZIMUTH = "azimuth"
ATTR_ELEVATION = "elevation"
ATTR_PRESET = "preset"


def _finite(value: object) -> float:
    number = vol.Coerce(float)(value)
    if not math.isfinite(number):
        raise vol.Invalid("not a number")
    return number


DEVICE_SCHEMA = vol.Schema({vol.Required(ATTR_DEVICE_ID): cv.string})
ROTATE_SCHEMA = vol.All(
    DEVICE_SCHEMA.extend({vol.Optional(ATTR_AZIMUTH): _finite, vol.Optional(ATTR_ELEVATION): _finite}),
    cv.has_at_least_one_key(ATTR_AZIMUTH, ATTR_ELEVATION),
)
PRESET_SCHEMA = DEVICE_SCHEMA.extend({vol.Required(ATTR_PRESET): vol.All(cv.string, vol.Length(min=1))})


def _commander(hass: HomeAssistant, call: ServiceCall) -> DriveCommander:
    """The command sender of the Drive the action names."""
    device = dr.async_get(hass).async_get(call.data[ATTR_DEVICE_ID])
    drive_id = next((ident for domain, ident in device.identifiers if domain == DOMAIN), None) if device else None
    if drive_id is not None:
        for entry in hass.config_entries.async_entries(DOMAIN):
            if entry.state is not ConfigEntryState.LOADED:
                continue
            for coordinator in entry.runtime_data.stations.values():
                if coordinator.data is not None and drive_id in coordinator.data.drives:
                    return coordinator.commander(drive_id)
    raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_device")


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions (once, for every config entry)."""

    async def rotate(call: ServiceCall) -> None:
        await _commander(hass, call).rotate(call.data.get(ATTR_AZIMUTH), call.data.get(ATTR_ELEVATION))

    async def goto_preset(call: ServiceCall) -> None:
        commander = _commander(hass, call)
        drive = commander.coordinator.data.drives[commander.drive_id]
        preset_id = find_preset(drive, call.data[ATTR_PRESET])
        if preset_id is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_preset",
                translation_placeholders={"preset": call.data[ATTR_PRESET]},
            )
        await commander.goto_preset(preset_id)

    async def stop(call: ServiceCall) -> None:
        await _commander(hass, call).stop()

    async def clear_fault(call: ServiceCall) -> None:
        await _commander(hass, call).clear_fault()

    hass.services.async_register(DOMAIN, SERVICE_ROTATE, rotate, schema=ROTATE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_GOTO_PRESET, goto_preset, schema=PRESET_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_STOP, stop, schema=DEVICE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_CLEAR_FAULT, clear_fault, schema=DEVICE_SCHEMA)
