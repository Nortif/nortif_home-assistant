"""Set up from the UI: token, stations, errors, duplicates, re-authentication and options."""

from __future__ import annotations

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.nortif.const import CONF_STATIONS, CONF_TOKEN, DOMAIN

from .fake_control import STATION, TOKEN, FakeControl


async def _start(hass: HomeAssistant) -> dict:
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})


async def test_full_flow(hass: HomeAssistant, fake: FakeControl) -> None:
    """A valid token lists the stations; the entry keeps the token and the chosen stations."""
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert "tokens_page" in result["description_placeholders"]

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: f"  {TOKEN} "})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "stations"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_STATIONS: [STATION]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Alex Smith (N0CALL)"
    assert result["data"] == {CONF_TOKEN: TOKEN, CONF_STATIONS: [STATION]}
    await hass.async_block_till_done()
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_invalid_token(hass: HomeAssistant, fake: FakeControl) -> None:
    """A wrong token shows invalid_auth."""
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: "nt_wrong"})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_auth"}


async def test_cannot_connect(hass: HomeAssistant, fake: FakeControl, caplog: pytest.LogCaptureFixture) -> None:
    """A server error shows cannot_connect and logs the status, never the token."""
    fake.state.fail_status = 503
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: TOKEN})
    assert result["errors"] == {"base": "cannot_connect"}
    assert "Checking the Nortif token failed: http_503 (HTTP 503)" in caplog.text
    assert TOKEN not in caplog.text


async def test_no_answer(
    hass: HomeAssistant, fake: FakeControl, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """No answer at all shows cannot_connect and logs the connection error."""
    monkeypatch.setenv("NORTIF_API_URL", "http://127.0.0.1:9")  # nothing listens there
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: TOKEN})
    assert result["errors"] == {"base": "cannot_connect"}
    assert "Checking the Nortif token failed: Cannot reach Nortif Control (" in caplog.text
    assert "(no answer)" in caplog.text
    assert TOKEN not in caplog.text


async def test_no_stations(hass: HomeAssistant, fake: FakeControl) -> None:
    """A token without stations cannot be set up."""
    fake.state.stations = []
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: TOKEN})
    assert result["errors"] == {"base": "no_stations"}


async def test_same_token_twice(hass: HomeAssistant, fake: FakeControl) -> None:
    """The same token is set up only once."""
    MockConfigEntry(domain=DOMAIN, data={CONF_TOKEN: TOKEN, CONF_STATIONS: [STATION]}).add_to_hass(hass)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: TOKEN})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_station_with_another_token(hass: HomeAssistant, fake: FakeControl) -> None:
    """A station another token already shows is not offered again (its entities would clash)."""
    MockConfigEntry(domain=DOMAIN, data={CONF_TOKEN: "nt_other", CONF_STATIONS: [STATION]}).add_to_hass(hass)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: TOKEN})
    assert result["errors"] == {"base": "stations_configured"}


async def test_reauth(hass: HomeAssistant, fake: FakeControl) -> None:
    """A revoked token asks for a new one; a valid new token is stored."""
    entry = MockConfigEntry(domain=DOMAIN, title="Alex", data={CONF_TOKEN: "nt_old", CONF_STATIONS: [STATION]})
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: "nt_still_wrong"})
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: TOKEN})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_TOKEN] == TOKEN
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_options_change_stations(hass: HomeAssistant, fake: FakeControl) -> None:
    """The options list the token's stations and keep the chosen ones."""
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_TOKEN: TOKEN, CONF_STATIONS: [STATION]})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_STATIONS: []})
    assert result["errors"] == {"base": "no_station_chosen"}
    result = await hass.config_entries.options.async_configure(result["flow_id"], {CONF_STATIONS: [STATION]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.data[CONF_STATIONS] == [STATION]
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_reauth_and_options_log_why(
    hass: HomeAssistant, fake: FakeControl, caplog: pytest.LogCaptureFixture
) -> None:
    """Re-authentication and the options log the reason when Nortif Control fails too."""
    entry = MockConfigEntry(domain=DOMAIN, title="Alex", data={CONF_TOKEN: TOKEN, CONF_STATIONS: [STATION]})
    entry.add_to_hass(hass)
    fake.state.fail_status = 502
    result = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_TOKEN: TOKEN})
    assert result["errors"] == {"base": "cannot_connect"}
    assert caplog.text.count("(HTTP 502)") == 1
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"
    assert caplog.text.count("(HTTP 502)") == 2
    assert TOKEN not in caplog.text
