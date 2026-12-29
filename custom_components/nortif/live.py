"""One live stream (Server-Sent Events) of a station, kept open with reconnects."""

from __future__ import annotations

import asyncio
import codecs
import contextlib
import json
import logging
from collections.abc import Callable
from enum import StrEnum
from http import HTTPStatus
from typing import Any

from .api import NortifApiError, NortifClient
from .sse import SseEvent, SseParser

_LOGGER = logging.getLogger(__name__)

# Reconnect pauses: 1 s doubling to 30 s, as the Station Bridge and the Node-RED nodes.
BACKOFF_MIN = 1.0
BACKOFF_MAX = 30.0
# Nortif Control sends a comment every 20 s; a stream silent for this long is considered dead.
IDLE_TIMEOUT = 65.0


class LinkState(StrEnum):
    """State of the link to the live stream."""

    CONNECTING = "connecting"
    LIVE = "live"
    UNREACHABLE = "unreachable"  # no answer, retrying
    RATE_LIMITED = "rate_limited"  # 429, waiting for Retry-After
    UNAUTHORIZED = "unauthorized"  # token missing, expired or revoked; not retried
    FORBIDDEN = "forbidden"  # the token may not read this station; not retried
    NOT_FOUND = "not_found"  # no such station for this token; not retried


STOPPED_STATES = frozenset({LinkState.UNAUTHORIZED, LinkState.FORBIDDEN, LinkState.NOT_FOUND})

EventCallback = Callable[[str, dict[str, Any]], None]
LinkCallback = Callable[[LinkState, str | None], None]


class StationStream:
    """The live stream of one station.

    Reconnects with back-off and Last-Event-ID; Nortif Control answers a reconnect with a fresh snapshot of every
    Drive. `on_event` gets the event name and its JSON data; `on_link` gets every change of the link state.
    """

    def __init__(
        self,
        client: NortifClient,
        station_id: str,
        on_event: EventCallback,
        on_link: LinkCallback,
        *,
        backoff_min: float = BACKOFF_MIN,
        idle_timeout: float = IDLE_TIMEOUT,
    ) -> None:
        """Prepare the stream; `start` opens it."""
        self._client = client
        self.station_id = station_id
        self._on_event = on_event
        self._on_link = on_link
        self._backoff_min = backoff_min
        self._idle_timeout = idle_timeout
        self.link = LinkState.CONNECTING
        self.error: str | None = None
        self.last_event_id: str | None = None
        self._task: asyncio.Task[None] | None = None

    def start(self, create_task: Callable[..., asyncio.Task[None]]) -> None:
        """Start the read loop with the given task factory (Home Assistant's background tasks)."""
        if self._task is None or self._task.done():
            self._task = create_task(self._run(), f"nortif live stream {self.station_id}")

    async def stop(self) -> None:
        """Close the stream and wait for the read loop to end."""
        task, self._task = self._task, None
        if task and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    def _set_link(self, link: LinkState, error: str | None = None) -> None:
        if link == self.link and error == self.error:
            return
        self.link, self.error = link, error
        self._on_link(link, error)

    async def _run(self) -> None:
        backoff = self._backoff_min
        while True:
            self._set_link(LinkState.CONNECTING, None)
            wait = backoff
            try:
                response = await self._client.open_live(self.station_id, self.last_event_id)
                try:
                    self._set_link(LinkState.LIVE)
                    backoff = self._backoff_min
                    retry: list[float] = []
                    parser = SseParser(self._handle, retry.append)
                    decoder = codecs.getincrementaldecoder("utf-8")()
                    while True:
                        async with asyncio.timeout(self._idle_timeout):
                            chunk = await response.content.readany()
                        if not chunk:
                            break
                        parser.push(decoder.decode(chunk))
                    if retry:
                        backoff = min(max(retry[-1], self._backoff_min), BACKOFF_MAX)
                    wait = backoff
                    self._set_link(LinkState.UNREACHABLE, "The live stream ended")
                finally:
                    response.close()
            except NortifApiError as err:
                if err.status == HTTPStatus.UNAUTHORIZED:
                    self._set_link(LinkState.UNAUTHORIZED, str(err))
                    return
                if err.status == HTTPStatus.FORBIDDEN:
                    self._set_link(LinkState.FORBIDDEN, str(err))
                    return
                if err.status == HTTPStatus.NOT_FOUND:
                    self._set_link(LinkState.NOT_FOUND, str(err))
                    return
                if err.status == HTTPStatus.TOO_MANY_REQUESTS:
                    wait = max(err.retry_after if err.retry_after is not None else BACKOFF_MAX, self._backoff_min)
                    self._set_link(LinkState.RATE_LIMITED, str(err))
                else:
                    self._set_link(LinkState.UNREACHABLE, str(err))
            except TimeoutError:
                self._set_link(LinkState.UNREACHABLE, "The live stream stopped answering")
            except Exception as err:  # any read failure means: reconnect
                self._set_link(LinkState.UNREACHABLE, f"The live stream failed ({err.__class__.__name__})")
            _LOGGER.debug("Live stream of station %s: reconnecting in %.0f s", self.station_id, wait)
            await asyncio.sleep(wait)
            backoff = min(backoff * 2, BACKOFF_MAX)

    def _handle(self, event: SseEvent) -> None:
        if event.id is not None:
            self.last_event_id = event.id
        try:
            data = json.loads(event.data)
        except ValueError:
            _LOGGER.warning("Nortif live stream: an event %r with invalid JSON was ignored", event.event)
            return
        if not isinstance(data, dict):
            return
        try:
            self._on_event(event.event, data)
        except Exception:
            _LOGGER.exception("Nortif live stream: handling the event %r failed", event.event)
