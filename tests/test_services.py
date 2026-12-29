"""Actions and command buttons: what reaches Nortif Control, shaping, errors."""

from __future__ import annotations

import asyncio

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nortif.const import DOMAIN
from custom_components.nortif.shaper import ShaperConfig

from .common import setup_entry, until
from .fake_control import DRIVE, STATION, TOKEN, FakeControl


async def _ready(hass: HomeAssistant, interval: float = 0.3) -> tuple[MockConfigEntry, str]:
    """Set up with a short shaper interval; answers the entry and the Drive's device ID."""
    entry = await setup_entry(hass)
    entry.runtime_data.stations[STATION].commander(DRIVE).shaper.cfg = ShaperConfig(min_interval=interval)
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, DRIVE), entry.entry_id)
    assert device is not None
    return entry, device.id


def _bodies(fake: FakeControl) -> list[dict]:
    return [c["body"] for c in fake.state.commands]


async def _call(hass: HomeAssistant, service: str, **data: object) -> None:
    await hass.services.async_call(DOMAIN, service, data, blocking=True)


async def test_rotate(hass: HomeAssistant, fake: FakeControl) -> None:
    """Azimuth, elevation, both (one command with targets), and an azimuth outside 0-360."""
    _, device_id = await _ready(hass, interval=0.01)
    await _call(hass, "rotate", device_id=device_id, azimuth=120)
    await asyncio.sleep(0.05)
    await _call(hass, "rotate", device_id=device_id, elevation=30)
    await asyncio.sleep(0.05)
    await _call(hass, "rotate", device_id=device_id, azimuth=200, elevation=45)
    await asyncio.sleep(0.05)
    await _call(hass, "rotate", device_id=device_id, azimuth=-10)
    assert _bodies(fake) == [
        {"name": "rotate", "args": {"ch": 1, "deg": 120}, "expires_in_s": 10},
        {"name": "rotate", "args": {"ch": 2, "deg": 30}, "expires_in_s": 10},
        {"name": "rotate", "args": {"targets": [{"ch": 1, "deg": 200}, {"ch": 2, "deg": 45}]}, "expires_in_s": 10},
        {"name": "rotate", "args": {"ch": 1, "deg": 350}, "expires_in_s": 10},
    ]
    keys = [c["key"] for c in fake.state.commands]
    assert all(keys) and len(set(keys)) == len(keys)


async def test_one_rotate_per_rotator_on_old_firmware(hass: HomeAssistant, fake: FakeControl) -> None:
    """A Drive that refuses `targets` (409) gets one rotate per rotator, now and for later moves."""
    _, device_id = await _ready(hass, interval=0.01)
    fake.state.targets_supported = False
    await _call(hass, "rotate", device_id=device_id, azimuth=200, elevation=45)
    await asyncio.sleep(0.05)
    await _call(hass, "rotate", device_id=device_id, azimuth=210, elevation=40)
    assert [b["args"] for b in _bodies(fake)] == [
        {"ch": 1, "deg": 200},
        {"ch": 2, "deg": 45},
        {"ch": 1, "deg": 210},
        {"ch": 2, "deg": 40},
    ]


async def test_latest_move_wins(hass: HomeAssistant, fake: FakeControl) -> None:
    """Moves within the interval wait; only the latest is sent."""
    _, device_id = await _ready(hass)
    for azimuth in (10, 20, 30):
        await _call(hass, "rotate", device_id=device_id, azimuth=azimuth)
    assert [b["args"]["deg"] for b in _bodies(fake)] == [10]
    await until(lambda: len(fake.state.commands) == 2)
    await asyncio.sleep(0.4)
    assert [b["args"]["deg"] for b in _bodies(fake)] == [10, 30]


async def test_stop_first(hass: HomeAssistant, fake: FakeControl) -> None:
    """Stop goes out at once and drops the waiting move."""
    _, device_id = await _ready(hass)
    await _call(hass, "rotate", device_id=device_id, azimuth=10)
    await _call(hass, "rotate", device_id=device_id, azimuth=50)
    await _call(hass, "stop", device_id=device_id)
    await asyncio.sleep(0.5)
    assert _bodies(fake) == [
        {"name": "rotate", "args": {"ch": 1, "deg": 10}, "expires_in_s": 10},
        {"name": "stop", "args": {}},
    ]


async def test_rate_limited_retry(hass: HomeAssistant, fake: FakeControl) -> None:
    """A 429 is not an error for the caller: the move is sent again after Retry-After."""
    _, device_id = await _ready(hass)
    fake.state.next_429 = 1
    await _call(hass, "rotate", device_id=device_id, azimuth=77)
    assert fake.state.commands == []
    await until(lambda: len(fake.state.commands) == 1, timeout=3)
    assert _bodies(fake)[0]["args"] == {"ch": 1, "deg": 77}


async def test_presets_stop_clear_fault(hass: HomeAssistant, fake: FakeControl) -> None:
    """Preset by name (case ignored) or ID, from the action and the select; Stop button; clear fault."""
    _, device_id = await _ready(hass)
    await _call(hass, "goto_preset", device_id=device_id, preset="usa")
    await _call(hass, "goto_preset", device_id=device_id, preset="p3")
    await hass.services.async_call(
        "select", "select_option", {"entity_id": "select.tower_preset", "option": "Europe"}, blocking=True
    )
    await hass.services.async_call("button", "press", {"entity_id": "button.tower_stop"}, blocking=True)
    await _call(hass, "clear_fault", device_id=device_id)
    assert _bodies(fake) == [
        {"name": "goto_preset", "args": {"preset": "p2"}},
        {"name": "goto_preset", "args": {"preset": "p3"}},
        {"name": "goto_preset", "args": {"preset": "p1"}},
        {"name": "stop", "args": {}},
        {"name": "clear_fault", "args": {}},
    ]


async def test_preset_cancels_waiting_move(hass: HomeAssistant, fake: FakeControl) -> None:
    """A preset drops a move that waits for the interval."""
    _, device_id = await _ready(hass)
    await _call(hass, "rotate", device_id=device_id, azimuth=10)
    await _call(hass, "rotate", device_id=device_id, azimuth=90)
    await _call(hass, "goto_preset", device_id=device_id, preset="Park")
    await asyncio.sleep(0.5)
    assert [b["name"] for b in _bodies(fake)] == ["rotate", "goto_preset"]


@pytest.mark.parametrize(
    ("data", "key"),
    [
        ({"elevation": 200}, "bad_elevation"),
        ({"preset": "Nowhere"}, "unknown_preset"),
    ],
)
async def test_invalid_requests(hass: HomeAssistant, fake: FakeControl, data: dict, key: str) -> None:
    """Values the Drive cannot take are refused before anything is sent."""
    _, device_id = await _ready(hass)
    service = "goto_preset" if "preset" in data else "rotate"
    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, service, device_id=device_id, **data)
    assert err.value.translation_key == key
    assert fake.state.commands == []


async def test_unknown_device(hass: HomeAssistant, fake: FakeControl) -> None:
    """A device that is not a Drive of a loaded entry is refused."""
    await _ready(hass)
    with pytest.raises(ServiceValidationError) as err:
        await _call(hass, "stop", device_id="not-a-device")
    assert err.value.translation_key == "unknown_device"


async def test_rotate_needs_a_target(hass: HomeAssistant, fake: FakeControl) -> None:
    """Rotate needs an azimuth, an elevation or both."""
    _, device_id = await _ready(hass)
    with pytest.raises(Exception, match="at least one"):
        await _call(hass, "rotate", device_id=device_id)


@pytest.mark.parametrize(
    ("status", "code", "key"),
    [
        (403, "forbidden", "forbidden"),
        (409, "device_offline", "device_offline"),
        (503, "unavailable", "cannot_connect"),
        (422, "invalid_args", "command_refused"),
    ],
)
async def test_command_errors(hass: HomeAssistant, fake: FakeControl, status: int, code: str, key: str) -> None:
    """Refused commands become translated errors; the token never appears in them."""
    _, device_id = await _ready(hass)
    fake.state.command_fail = (status, code)
    for service, data in (("rotate", {"azimuth": 10}), ("goto_preset", {"preset": "USA"}), ("stop", {})):
        with pytest.raises(HomeAssistantError) as err:
            await _call(hass, service, device_id=device_id, **data)
        assert err.value.translation_key == key
        assert TOKEN not in str(err.value)
