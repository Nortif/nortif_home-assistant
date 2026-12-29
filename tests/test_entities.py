"""Entities of a Drive: sensors, online, presets, Stop; added and removed with the station."""

from __future__ import annotations

from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nortif.const import DOMAIN
from custom_components.nortif.live import LinkState

from .common import setup_entry, until
from .fake_control import DRIVE, STATION, FakeControl


def _telemetry(az: float, el: float, az_state: str = "idle", az_target: float | None = None) -> dict:
    return {
        "type": "state",
        "device_id": DRIVE,
        "state": {
            "rotators": [
                {"ch": 1, "state": az_state, "position_deg": az, "target_deg": az_target},
                {"ch": 2, "state": "idle", "position_deg": el, "target_deg": None},
            ]
        },
    }


async def _live(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    coordinator = entry.runtime_data.stations[STATION]
    await until(lambda: coordinator.stream.link is LinkState.LIVE)


async def test_device_and_entities(hass: HomeAssistant, fake: FakeControl) -> None:
    """One device per Drive with its sensors, online, preset select and Stop; names come from the translations."""
    entry = await setup_entry(hass)
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, DRIVE), entry.entry_id)
    assert device is not None
    assert (device.name, device.manufacturer, device.model) == ("Tower", "Nortif", "Drive")
    assert device.serial_number == "drv-a0b1c2d3e4f5"
    assert device.sw_version == "0.1.60"
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert sorted(e.entity_id for e in entities) == [
        "binary_sensor.tower_online",
        "button.tower_stop",
        "select.tower_preset",
        "sensor.tower_azimuth",
        "sensor.tower_azimuth_state",
        "sensor.tower_azimuth_target",
        "sensor.tower_elevation",
        "sensor.tower_elevation_state",
        "sensor.tower_elevation_target",
    ]
    assert all(e.device_id == device.id for e in entities)

    assert hass.states.get("sensor.tower_azimuth").state == "100.0"
    assert hass.states.get("sensor.tower_azimuth").attributes["unit_of_measurement"] == "°"
    assert hass.states.get("sensor.tower_elevation").state == "20.0"
    assert hass.states.get("sensor.tower_azimuth_state").state == "idle"
    assert hass.states.get("sensor.tower_azimuth_target").state == STATE_UNKNOWN
    assert hass.states.get("binary_sensor.tower_online").state == STATE_ON
    preset = hass.states.get("select.tower_preset")
    assert preset.attributes["options"] == ["Europe", "USA", "Park"]
    assert preset.state == STATE_UNKNOWN


async def test_live_updates(hass: HomeAssistant, fake: FakeControl) -> None:
    """Positions, states, targets and the current preset follow the live stream."""
    entry = await setup_entry(hass)
    await _live(hass, entry)
    await fake.push("state", _telemetry(80.27, 20, "moving_ccw", 45))
    await until(lambda: hass.states.get("sensor.tower_azimuth").state == "80.3")
    assert hass.states.get("sensor.tower_azimuth_state").state == "moving_ccw"
    assert hass.states.get("sensor.tower_azimuth_target").state == "45.0"
    # Moving: not yet at the preset.
    assert hass.states.get("select.tower_preset").state == STATE_UNKNOWN

    await fake.push("state", _telemetry(45.4, 20))
    await until(lambda: hass.states.get("select.tower_preset").state == "Europe")
    # Both targets of a preset must be reached.
    await fake.push("state", _telemetry(300, 25))
    await until(lambda: hass.states.get("sensor.tower_azimuth").state == "300.0")
    assert hass.states.get("select.tower_preset").state == STATE_UNKNOWN
    await fake.push("state", _telemetry(299.5, 10.2))
    await until(lambda: hass.states.get("select.tower_preset").state == "USA")


async def test_offline(hass: HomeAssistant, fake: FakeControl) -> None:
    """An offline Drive: online is off, the other entities are unavailable."""
    entry = await setup_entry(hass)
    await _live(hass, entry)
    await fake.push("status", {"type": "status", "device_id": DRIVE, "online": False})
    await until(lambda: hass.states.get("binary_sensor.tower_online").state == STATE_OFF)
    for entity_id in ("sensor.tower_azimuth", "select.tower_preset", "button.tower_stop"):
        assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
    await fake.push("status", {"type": "status", "device_id": DRIVE, "online": True})
    await until(lambda: hass.states.get("sensor.tower_azimuth").state != STATE_UNAVAILABLE)


async def test_follow_preset_current(hass: HomeAssistant, fake: FakeControl) -> None:
    """A follow preset (no fixed target) is current after it was sent, until another command."""
    entry = await setup_entry(hass)
    await _live(hass, entry)
    drive = entry.runtime_data.stations[STATION].data.drives[DRIVE]
    drive.config["presets"].append({"id": "p4", "name": "Moon", "follow": {"id": "c_moon", "az_ch": 1}})
    command = {"id": "c1", "name": "goto_preset", "args": {"preset": "p4"}, "status": "accepted"}
    await fake.push("command", {"type": "command", "device_id": DRIVE, "command": command})
    await until(lambda: hass.states.get("select.tower_preset").state == "Moon")
    rotate = {"id": "c2", "name": "rotate", "args": {"ch": 1, "deg": 10}, "status": "sent"}
    await fake.push("command", {"type": "command", "device_id": DRIVE, "command": rotate})
    await until(lambda: hass.states.get("select.tower_preset").state == STATE_UNKNOWN)


async def test_removed_drive(hass: HomeAssistant, fake: FakeControl) -> None:
    """A Drive that leaves the station loses its device and entities."""
    entry = await setup_entry(hass)
    await _live(hass, entry)
    registry = dr.async_get(hass)
    assert registry.async_get_device_by_identifier((DOMAIN, DRIVE), entry.entry_id) is not None
    await fake.push("removed", {"type": "removed", "device_id": DRIVE})
    await until(lambda: registry.async_get_device_by_identifier((DOMAIN, DRIVE), entry.entry_id) is None)
    await hass.async_block_till_done()
    assert er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id) == []
