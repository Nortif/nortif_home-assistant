"""Setup, the live stream and unloading."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nortif.const import CONF_STATIONS, CONF_TOKEN, DOMAIN
from custom_components.nortif.live import LinkState

from .fake_control import DRIVE, STATION, TOKEN, FakeControl


async def until(check: Callable[[], bool], timeout: float = 5.0) -> None:
    """Wait until `check` is true."""
    async with asyncio.timeout(timeout):
        while not check():
            await asyncio.sleep(0.02)


async def _setup(hass: HomeAssistant, token: str = TOKEN) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="Alex", data={CONF_TOKEN: token, CONF_STATIONS: [STATION]})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_setup_component(hass: HomeAssistant) -> None:
    """The integration sets up without configuration."""
    assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()
    assert DOMAIN in hass.config.components


async def test_setup_loads_station_and_follows_stream(hass: HomeAssistant, fake: FakeControl) -> None:
    """The station, its Drive (not the Sense) and presets load; the live stream updates the position."""
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED
    coordinator = entry.runtime_data.stations[STATION]
    data = coordinator.data
    assert data.name == "Home"
    assert data.latitude == 40.4
    assert list(data.drives) == [DRIVE]
    drive = data.drives[DRIVE]
    assert drive.title == "Tower"
    assert [p["id"] for p in drive.presets()] == ["p1", "p2", "p3"]
    assert [r["role"] for r in drive.rotators()] == ["azimuth", "elevation"]

    await until(lambda: coordinator.stream.link is LinkState.LIVE)
    await fake.push(
        "state",
        {
            "type": "state",
            "device_id": DRIVE,
            "state": {
                "rotators": [
                    {"ch": 1, "state": "moving", "position_deg": 123.4, "target_deg": 180},
                ]
            },
        },
    )
    await until(lambda: (coordinator.data.drives[DRIVE].rotator_state(1) or {}).get("position_deg") == 123.4)
    assert coordinator.data.drives[DRIVE].rotator_state(1)["state"] == "moving"

    await fake.push("status", {"type": "status", "device_id": DRIVE, "online": False})
    await until(lambda: coordinator.data.drives[DRIVE].online is False)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await until(lambda: fake.state.live_open == 0)


async def test_stream_reconnects_with_last_event_id(hass: HomeAssistant, fake: FakeControl) -> None:
    """A dropped stream reconnects and sends Last-Event-ID; only one stream per station is open."""
    entry = await _setup(hass)
    coordinator = entry.runtime_data.stations[STATION]
    await until(lambda: coordinator.stream.link is LinkState.LIVE and coordinator.stream.last_event_id is not None)
    coordinator.stream._backoff_min = 0.05  # keep the test short
    await fake.drop_live()
    await until(lambda: fake.state.live_requests >= 2, timeout=10)
    assert fake.state.last_event_ids[0] is None
    assert fake.state.last_event_ids[1] is not None
    await until(lambda: coordinator.stream.link is LinkState.LIVE)
    assert fake.state.live_open == 1
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_revoked_token_starts_reauth(hass: HomeAssistant, fake: FakeControl) -> None:
    """A token that stops working while loaded stops the stream and asks for a new token."""
    entry = await _setup(hass)
    coordinator = entry.runtime_data.stations[STATION]
    await until(lambda: coordinator.stream.link is LinkState.LIVE)
    coordinator.stream._backoff_min = 0.05  # keep the test short
    coordinator.client._token = "nt_revoked"  # simulate a revocation
    await fake.drop_live()
    await until(lambda: coordinator.stream.link is LinkState.UNAUTHORIZED, timeout=10)
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert any(f["context"]["source"] == "reauth" for f in flows)
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_setup_with_invalid_token(hass: HomeAssistant, fake: FakeControl) -> None:
    """A token refused at start-up puts the entry in setup error and asks for a new token."""
    entry = await _setup(hass, token="nt_wrong")
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert any(f["context"]["source"] == "reauth" for f in flows)


async def test_setup_retries_when_unreachable(hass: HomeAssistant, fake: FakeControl) -> None:
    """No answer at start-up: Home Assistant retries later."""
    fake.state.fail_status = 503
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.SETUP_RETRY
