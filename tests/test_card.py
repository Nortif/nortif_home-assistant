"""What the antenna card reads (websocket commands) and how the integration serves it."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from custom_components.nortif import card
from custom_components.nortif.const import DOMAIN

from .common import setup_entry
from .fake_control import DRIVE, FakeControl


async def test_ws_drives_and_drive(hass: HomeAssistant, fake: FakeControl, hass_ws_client) -> None:
    """The editor lists the Drives; the card gets one Drive's rotators, entities, presets and station position."""
    entry = await setup_entry(hass)
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, DRIVE), entry.entry_id)
    assert device is not None
    client = await hass_ws_client(hass)

    await client.send_json_auto_id({"type": "nortif/drives"})
    msg = await client.receive_json()
    assert msg["success"]
    assert msg["result"] == [{"device_id": device.id, "name": "Tower", "station": "Home"}]

    await client.send_json_auto_id({"type": "nortif/drive", "device_id": device.id})
    msg = await client.receive_json()
    assert msg["success"]
    drive = msg["result"]
    assert drive["name"] == "Tower"
    assert drive["station"] == {"name": "Home", "callsign": "N0CALL", "position": {"latitude": 40.4, "longitude": -3.5}}
    assert drive["rotators"][0] == {
        "ch": 1,
        "role": "azimuth",
        "name": "Rotator 1",
        "bidirectional": False,
        "limits": {"ccw_deg": 0, "cw_deg": 360},
        "entities": {
            "position": "sensor.tower_azimuth",
            "state": "sensor.tower_azimuth_state",
            "target": "sensor.tower_azimuth_target",
        },
    }
    assert drive["rotators"][1]["entities"]["position"] == "sensor.tower_elevation"
    assert drive["presets"] == [
        {"id": "p1", "label": "Europe"},
        {"id": "p2", "label": "USA"},
        {"id": "p3", "label": "Park"},
    ]
    assert drive["entities"] == {
        "online": "binary_sensor.tower_online",
        "preset": "select.tower_preset",
        "stop": "button.tower_stop",
    }

    await client.send_json_auto_id({"type": "nortif/drive", "device_id": "nope"})
    msg = await client.receive_json()
    assert not msg["success"]
    assert msg["error"]["code"] == "not_found"


async def test_card_served_and_loaded(hass: HomeAssistant, tmp_path: Path) -> None:
    """With the frontend loaded, the card is served at /nortif_static and added to the dashboards with its version."""
    (tmp_path / card.CARD_FILE).write_text("// card", encoding="utf-8")
    hass.config.components.add("frontend")
    http = MagicMock()
    http.async_register_static_paths = AsyncMock()
    with (
        patch.object(hass, "http", http),
        patch.object(card, "CARD_DIR", tmp_path),
        patch.object(card, "add_extra_js_url") as add_js,
    ):
        await card.async_register_card(hass)
    (config,) = http.async_register_static_paths.call_args.args[0]
    assert (config.url_path, config.path, config.cache_headers) == ("/nortif_static", str(tmp_path), False)
    manifest = Path(card.__file__).with_name("manifest.json")
    version = json.loads(manifest.read_text(encoding="utf-8"))["version"]
    add_js.assert_called_once_with(hass, f"/nortif_static/nortif-card.js?v={version}")


async def test_card_missing(hass: HomeAssistant, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Without the built card (a source checkout), the integration still works and says so."""
    hass.config.components.add("frontend")
    http = MagicMock()
    http.async_register_static_paths = AsyncMock()
    with (
        patch.object(hass, "http", http),
        patch.object(card, "CARD_DIR", tmp_path),
        patch.object(card, "add_extra_js_url") as add_js,
    ):
        await card.async_register_card(hass)
    http.async_register_static_paths.assert_not_called()
    add_js.assert_not_called()
    assert "antenna card is missing" in caplog.text


async def test_card_without_frontend(hass: HomeAssistant) -> None:
    """Without the frontend (no dashboards), nothing is registered."""
    with patch.object(card, "add_extra_js_url") as add_js:
        await card.async_register_card(hass)
    add_js.assert_not_called()
