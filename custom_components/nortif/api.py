"""Nortif Control REST client for the routes that accept personal API tokens.

Requests and answers follow the public OpenAPI document of Nortif Control; nothing here is invented on the
Home Assistant side. The token travels only in the Authorization header and never appears in an error message.
"""

from __future__ import annotations

import os
import time
import uuid
from email.utils import parsedate_to_datetime
from http import HTTPStatus
from typing import Any
from urllib.parse import quote, urlsplit

import aiohttp

from .const import DEFAULT_API_URL

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=15)
# The live stream has no total limit; the idle limit is checked by the reader (live.py).
LIVE_TIMEOUT = aiohttp.ClientTimeout(total=None, connect=15, sock_connect=15)


class NortifApiError(Exception):
    """An error answer of Nortif Control (RFC 9457 problem details), or no answer (status 0, code `network`)."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        *,
        retry_after: float | None = None,
        request_id: str | None = None,
    ) -> None:
        """Keep the parts of the problem details that callers act on."""
        super().__init__(message)
        self.status = status
        self.code = code
        self.retry_after = retry_after
        self.request_id = request_id


def api_base_url() -> str:
    """The API address: DEFAULT_API_URL, or NORTIF_API_URL on the host (development and tests only)."""
    return os.environ.get("NORTIF_API_URL") or DEFAULT_API_URL


def check_base_url(raw: str) -> str:
    """Accept HTTPS, or plain HTTP only to this computer (tests, a local development Control)."""
    parts = urlsplit(raw)
    host = parts.hostname or ""
    local = host in ("127.0.0.1", "localhost", "::1") or host.endswith(".localhost")
    if parts.scheme != "https" and not (parts.scheme == "http" and local):
        raise NortifApiError(0, "insecure_url", "The API address must start with https://")
    if parts.username or parts.password:
        raise NortifApiError(0, "insecure_url", "The API address must not hold a password")
    return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"


def parse_retry_after(value: str | None) -> float | None:
    """Seconds or an HTTP date from Retry-After, as seconds."""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
    except TypeError, ValueError:
        return None


async def to_error(response: aiohttp.ClientResponse) -> NortifApiError:
    """Turn an error answer into a NortifApiError."""
    code = f"http_{response.status}"
    message = f"Nortif Control answered {response.status}"
    request_id = response.headers.get("x-request-id")
    try:
        body = await response.json(content_type=None)
    except aiohttp.ContentTypeError, ValueError:
        body = None
    if isinstance(body, dict):
        if isinstance(body.get("code"), str):
            code = body["code"]
        if isinstance(body.get("title"), str):
            message = f"{body['title']}: {body['detail']}" if body.get("detail") else body["title"]
        if isinstance(body.get("request_id"), str):
            request_id = body["request_id"]
    return NortifApiError(
        response.status,
        code,
        message,
        retry_after=parse_retry_after(response.headers.get("retry-after")),
        request_id=request_id,
    )


def _describe(err: BaseException) -> str:
    """A short reason for a failed connection, without the URL or headers."""
    if isinstance(err, TimeoutError):
        return "timed out"
    if isinstance(err, aiohttp.ClientConnectorError):
        return err.os_error.__class__.__name__ if err.os_error else "connection failed"
    return err.__class__.__name__


class NortifClient:
    """Nortif Control REST client for one personal API token."""

    def __init__(
        self, session: aiohttp.ClientSession, token: str, *, base_url: str | None = None, user_agent: str
    ) -> None:
        """Bind the client to a session and a token."""
        self._session = session
        self._token = token
        self.base_url = check_base_url(base_url or api_base_url())
        self._user_agent = user_agent

    def _headers(self, accept: str = "application/json") -> dict[str, str]:
        if not self._token:
            raise NortifApiError(401, "unauthorized", "No API token set")
        return {"Authorization": f"Bearer {self._token}", "Accept": accept, "User-Agent": self._user_agent}

    async def request(self, method: str, path: str, *, body: Any = None, headers: dict[str, str] | None = None) -> Any:
        """Send one request and answer the decoded JSON body (None for 204)."""
        all_headers = {**self._headers(), **(headers or {})}
        try:
            async with self._session.request(
                method,
                f"{self.base_url}{path}",
                json=body,
                headers=all_headers,
                timeout=REQUEST_TIMEOUT,
                allow_redirects=False,
            ) as response:
                if response.status >= HTTPStatus.MULTIPLE_CHOICES:
                    raise await to_error(response)
                if response.status == HTTPStatus.NO_CONTENT:
                    return None
                return await response.json(content_type=None)
        except NortifApiError:
            raise
        except (aiohttp.ClientError, TimeoutError) as err:
            raise NortifApiError(0, "network", f"Cannot reach Nortif Control ({_describe(err)})") from None

    async def me(self) -> dict[str, Any]:
        """Name and callsign of the token's owner."""
        return await self.request("GET", "/v1/me")

    async def stations(self) -> list[dict[str, Any]]:
        """The stations the token may use."""
        return await self.request("GET", "/v1/stations")

    async def station(self, station_id: str) -> dict[str, Any]:
        """One station: name, callsign, position."""
        return await self.request("GET", f"/v1/stations/{quote(station_id, safe='')}")

    async def station_devices(self, station_id: str) -> list[dict[str, Any]]:
        """The devices of a station."""
        return await self.request("GET", f"/v1/stations/{quote(station_id, safe='')}/devices")

    async def device(self, device_id: str) -> dict[str, Any]:
        """A Drive: details and configuration (rotators, presets)."""
        return await self.request("GET", f"/v1/devices/{quote(device_id, safe='')}")

    async def device_state(self, device_id: str) -> dict[str, Any]:
        """Latest state of a Drive: online and telemetry."""
        return await self.request("GET", f"/v1/devices/{quote(device_id, safe='')}/state")

    async def send_command(
        self, device_id: str, command: dict[str, Any], idempotency_key: str | None = None
    ) -> dict[str, Any]:
        """Send a command (rotate, stop, goto_preset, clear_fault); answers the command with status `sent`."""
        return await self.request(
            "POST",
            f"/v1/devices/{quote(device_id, safe='')}/commands",
            body=command,
            headers={"Idempotency-Key": idempotency_key or str(uuid.uuid4())},
        )

    async def open_live(self, station_id: str, last_event_id: str | None = None) -> aiohttp.ClientResponse:
        """Open the station's live stream (Server-Sent Events); the caller reads and closes the response."""
        headers = self._headers("text/event-stream")
        if last_event_id:
            headers["Last-Event-ID"] = last_event_id
        try:
            response = await self._session.get(
                f"{self.base_url}/v1/stations/{quote(station_id, safe='')}/live",
                headers=headers,
                timeout=LIVE_TIMEOUT,
                allow_redirects=False,
            )
        except (aiohttp.ClientError, TimeoutError) as err:
            raise NortifApiError(0, "network", f"Cannot reach Nortif Control ({_describe(err)})") from None
        if response.status >= HTTPStatus.MULTIPLE_CHOICES:
            try:
                raise await to_error(response)
            finally:
                response.release()
        return response
