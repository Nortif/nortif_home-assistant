"""A fake Nortif Control API on 127.0.0.1 for the tests: the token routes, the live stream and commands."""

from __future__ import annotations

import asyncio
import contextlib
import json
import uuid
from dataclasses import dataclass, field
from typing import Any

from aiohttp import web
from aiohttp.test_utils import TestServer

TOKEN = "nt_test_0123456789abcdef"
STATION = "0190a1b2-0000-7000-8000-000000000001"
DRIVE = "0190a1b2-0000-7000-8000-0000000000d1"
SENSE = "0190a1b2-0000-7000-8000-0000000000s1"


def config() -> dict[str, Any]:
    """Configuration of the fake Drive: an azimuth and an elevation rotator, three presets."""
    return {
        "name": "Tower",
        "rotators": [
            {
                "ch": 1,
                "name": "Rotator 1",
                "role": "azimuth",
                "enabled": True,
                "bidirectional": False,
                "limits": {"ccw_deg": 0, "cw_deg": 360},
            },
            {
                "ch": 2,
                "name": "Rotator 2",
                "role": "elevation",
                "enabled": True,
                "bidirectional": False,
                "limits": {"ccw_deg": 0, "cw_deg": 90},
            },
        ],
        "presets": [
            {"id": "p1", "name": "Europe", "targets": [{"ch": 1, "deg": 45}]},
            {"id": "p2", "name": "USA", "targets": [{"ch": 1, "deg": 300}, {"ch": 2, "deg": 10}]},
            {"id": "p3", "name": "Park", "parking": True, "targets": [{"ch": 1, "deg": 0}, {"ch": 2, "deg": 0}]},
        ],
    }


@dataclass
class FakeState:
    """What the fake answers, and what it received."""

    online: bool = True
    azimuth: float = 100.0
    elevation: float = 20.0
    stations: list[dict[str, Any]] = field(
        default_factory=lambda: [
            {"id": STATION, "name": "Home", "callsign": "N0CALL", "role": "owner", "latitude": 40.4, "longitude": -3.5}
        ]
    )
    requests: int = 0
    live_requests: int = 0
    live_open: int = 0
    last_event_ids: list[str | None] = field(default_factory=list)
    commands: list[dict[str, Any]] = field(default_factory=list)
    next_429: int = 0
    retry_after_s: int = 1
    fail_status: int | None = None  # answer every request with this status
    command_fail: tuple[int, str] | None = None  # answer commands with this status and code
    targets_supported: bool = True  # Drive firmware 0.1.54 or later: rotate with targets

    def telemetry(self) -> dict[str, Any]:
        """Telemetry of both rotators."""
        return {
            "v": 2,
            "rotators": [
                {"ch": 1, "state": "idle", "position_deg": self.azimuth, "target_deg": None},
                {"ch": 2, "state": "idle", "position_deg": self.elevation, "target_deg": None},
            ],
        }


class FakeControl:
    """Start with `await FakeControl.start()`; `url` is the API address."""

    def __init__(self) -> None:
        """Prepare the routes."""
        self.state = FakeState()
        self._event_id = 0
        self._live: set[web.StreamResponse] = set()
        self._server: TestServer | None = None
        app = web.Application()
        app.router.add_route("*", "/{tail:.*}", self._handle)
        self._app = app

    @classmethod
    async def start(cls) -> FakeControl:
        """Listen on a free port of 127.0.0.1."""
        fake = cls()
        fake._server = TestServer(fake._app, host="127.0.0.1")
        await fake._server.start_server()
        return fake

    @property
    def url(self) -> str:
        """Base address of the fake API."""
        assert self._server is not None
        return str(self._server.make_url("")).rstrip("/")

    async def close(self) -> None:
        """End every stream and stop listening."""
        await self.drop_live()
        if self._server is not None:
            await self._server.close()

    async def push(self, event: str, data: dict[str, Any]) -> None:
        """Send an event on every open live stream."""
        for resp in list(self._live):
            await self._write(resp, event, data)

    async def drop_live(self) -> None:
        """End every open live stream (the client must reconnect)."""
        for resp in list(self._live):
            self._live.discard(resp)
            with contextlib.suppress(ConnectionError, RuntimeError):
                await resp.write_eof()

    async def _write(self, resp: web.StreamResponse, event: str, data: dict[str, Any]) -> None:
        self._event_id += 1
        await resp.write(f"id: {self._event_id}\nevent: {event}\ndata: {json.dumps(data)}\n\n".encode())

    @staticmethod
    def _problem(status: int, code: str, headers: dict[str, str] | None = None) -> web.Response:
        body = {"type": f"https://docs.nortif.com/api/errors/{code}", "title": code, "status": status, "code": code}
        return web.json_response(body, status=status, headers=headers, content_type="application/problem+json")

    async def _handle(self, request: web.Request) -> web.StreamResponse:  # noqa: PLR0911
        s = self.state
        s.requests += 1
        path = request.path
        if s.fail_status is not None:
            return self._problem(s.fail_status, f"http_{s.fail_status}")
        if request.headers.get("Authorization") != f"Bearer {TOKEN}":
            if path.endswith("/live"):
                s.live_requests += 1
            return self._problem(401, "unauthorized")
        if request.method == "GET" and path == "/v1/me":
            return web.json_response({"name": "Alex Smith", "callsign": "N0CALL"})
        if request.method == "GET" and path == "/v1/stations":
            return web.json_response(s.stations)
        if request.method == "GET" and path == f"/v1/stations/{STATION}":
            return web.json_response(s.stations[0])
        if request.method == "GET" and path == f"/v1/stations/{STATION}/devices":
            return web.json_response(
                [
                    {
                        "id": DRIVE,
                        "uid": "drv-a0b1c2d3e4f5",
                        "type": "drive",
                        "online": s.online,
                        "hw_rev": "0.1",
                        "fw_version": "0.1.60",
                    },
                    {"id": SENSE, "uid": "sns-000000000001", "type": "sense", "online": True},
                ]
            )
        if request.method == "GET" and path == f"/v1/devices/{DRIVE}":
            return web.json_response(
                {
                    "id": DRIVE,
                    "uid": "drv-a0b1c2d3e4f5",
                    "type": "drive",
                    "name": "Tower",
                    "online": s.online,
                    "fw_version": "0.1.60",
                    "hw_rev": "0.1",
                    "config": config(),
                }
            )
        if request.method == "GET" and path == f"/v1/devices/{DRIVE}/state":
            return web.json_response({"device_id": DRIVE, "online": s.online, "telemetry": s.telemetry()})
        if request.method == "GET" and path == f"/v1/stations/{STATION}/live":
            return await self._live_stream(request)
        if request.method == "POST" and path == f"/v1/devices/{DRIVE}/commands":
            if s.next_429 > 0:
                s.next_429 -= 1
                return self._problem(429, "too_many_requests", {"Retry-After": str(s.retry_after_s)})
            if s.command_fail is not None:
                return self._problem(*s.command_fail)
            body = await request.json()
            if not s.targets_supported and "targets" in (body.get("args") or {}):
                return self._problem(409, "conflict")
            s.commands.append({"body": body, "key": request.headers.get("Idempotency-Key")})
            command = {
                "id": str(uuid.uuid4()),
                "device_id": DRIVE,
                "name": body["name"],
                "args": body.get("args") or {},
                "status": "sent",
                "code": None,
            }
            return web.json_response(command, status=202)
        return self._problem(404, "not_found")

    async def _live_stream(self, request: web.Request) -> web.StreamResponse:
        s = self.state
        s.live_requests += 1
        s.last_event_ids.append(request.headers.get("Last-Event-ID"))
        resp = web.StreamResponse(headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache"})
        await resp.prepare(request)
        s.live_open += 1
        self._live.add(resp)
        try:
            await resp.write(b": hello\n\n")
            await self._write(
                resp, "status", {"type": "status", "device_id": DRIVE, "online": s.online, "fw_version": "0.1.60"}
            )
            await self._write(resp, "state", {"type": "state", "device_id": DRIVE, "state": s.telemetry()})
            while resp in self._live:
                await asyncio.sleep(0.02)
        except ConnectionError, asyncio.CancelledError:
            pass
        finally:
            self._live.discard(resp)
            s.live_open -= 1
        return resp
