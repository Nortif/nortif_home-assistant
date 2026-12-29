"""The API client and the Server-Sent Events parser."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.nortif.api import NortifApiError, NortifClient, check_base_url, parse_retry_after
from custom_components.nortif.const import DEFAULT_API_URL
from custom_components.nortif.sse import SseEvent, SseParser

from .fake_control import DRIVE, STATION, TOKEN, FakeControl


def test_base_url_rules() -> None:
    """HTTPS only, plain HTTP only to this computer, no password."""
    assert check_base_url("https://staging-api.nortif.com/") == "https://staging-api.nortif.com"
    assert check_base_url("http://127.0.0.1:8123") == "http://127.0.0.1:8123"
    assert check_base_url("http://api.nortif.localhost") == "http://api.nortif.localhost"
    with pytest.raises(NortifApiError):
        check_base_url("http://api.nortif.com")
    with pytest.raises(NortifApiError):
        check_base_url("https://user:pass@api.nortif.com")


def test_default_host_exists_today() -> None:
    """api.nortif.com does not resolve before the production launch: the default is the staging API."""
    assert DEFAULT_API_URL == "https://staging-api.nortif.com"


def test_retry_after() -> None:
    """Seconds or an HTTP date."""
    assert parse_retry_after("7") == 7
    assert parse_retry_after(None) is None
    assert parse_retry_after("Wed, 21 Oct 2015 07:28:00 GMT") == 0


def test_sse_parser() -> None:
    """Events across chunks, CRLF, comments, multi-line data, ids and retry."""
    events: list[SseEvent] = []
    retries: list[float] = []
    p = SseParser(events.append, retries.append)
    p.push('\ufeff: keep-alive\n\nid: 1\nevent: state\ndata: {"a"')
    assert events == []
    p.push(": 1}\r")
    p.push("\n\r\ndata: one\ndata: two\nretry: 2500\n\n")
    assert events == [SseEvent("state", '{"a": 1}', "1"), SseEvent("message", "one\ntwo", "1")]
    assert retries == [2.5]


async def test_client_reads_and_sends(hass: HomeAssistant, fake: FakeControl) -> None:
    """Token routes answer; a command carries an Idempotency-Key; the token is never in an error."""
    client = NortifClient(async_get_clientsession(hass), TOKEN, user_agent="test")
    assert (await client.me())["callsign"] == "N0CALL"
    assert (await client.stations())[0]["id"] == STATION
    assert (await client.device(DRIVE))["config"]["presets"][0]["id"] == "p1"
    sent = await client.send_command(DRIVE, {"name": "rotate", "args": {"ch": 1, "deg": 90}})
    assert sent["status"] == "sent"
    assert fake.state.commands[0]["key"]

    bad = NortifClient(async_get_clientsession(hass), "nt_wrong_token", user_agent="test")
    with pytest.raises(NortifApiError) as err:
        await bad.me()
    assert err.value.status == 401
    assert err.value.code == "unauthorized"
    assert "nt_wrong_token" not in str(err.value)

    fake.state.next_429 = 1
    fake.state.retry_after_s = 3
    with pytest.raises(NortifApiError) as err:
        await client.send_command(DRIVE, {"name": "stop"})
    assert err.value.status == 429
    assert err.value.retry_after == 3


async def test_client_without_answer(hass: HomeAssistant, socket_enabled: None) -> None:
    """No server: status 0, code network."""
    client = NortifClient(async_get_clientsession(hass), TOKEN, base_url="http://127.0.0.1:9", user_agent="t")
    with pytest.raises(NortifApiError) as err:
        await client.me()
    assert err.value.status == 0
    assert err.value.code == "network"
