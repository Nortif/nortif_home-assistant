"""Incremental parser for a `text/event-stream` body (WHATWG HTML, "Server-sent events")."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class SseEvent:
    """One Server-Sent Event."""

    event: str
    data: str
    id: str | None


class SseParser:
    """Feed it text chunks as they arrive; it calls `on_event` for every complete event.

    Comment lines (the keep-alive that Nortif Control sends every 20 s) are ignored. `last_event_id` keeps the last
    `id` seen, for a reconnect.
    """

    def __init__(self, on_event: Callable[[SseEvent], None], on_retry: Callable[[float], None] | None = None) -> None:
        """Start with an empty buffer."""
        self._on_event = on_event
        self._on_retry = on_retry
        self.last_event_id: str | None = None
        self._buffer = ""
        self._event_type = ""
        self._data: list[str] = []
        self._event_id: str | None = None
        self._first = True

    def push(self, chunk: str) -> None:
        """Add text; complete lines are processed, an incomplete one waits for the next chunk."""
        if self._first:
            self._first = False
            chunk = chunk.removeprefix("\ufeff")
        self._buffer += chunk
        while True:
            lf = self._buffer.find("\n")
            cr = self._buffer.find("\r")
            if cr != -1 and (lf == -1 or cr < lf):
                # A CR at the very end may be the first half of CRLF: wait for the next chunk.
                if cr == len(self._buffer) - 1:
                    return
                end = cr
                nxt = cr + 2 if self._buffer[cr + 1] == "\n" else cr + 1
            elif lf != -1:
                end = lf
                nxt = lf + 1
            else:
                return
            line = self._buffer[:end]
            self._buffer = self._buffer[nxt:]
            self._line(line)

    def _line(self, line: str) -> None:
        if line == "":
            self._dispatch()
            return
        if line.startswith(":"):
            return
        field, sep, value = line.partition(":")
        if sep:
            value = value.removeprefix(" ")
        if field == "event":
            self._event_type = value
        elif field == "data":
            self._data.append(value)
        elif field == "id":
            if "\0" not in value:
                self._event_id = value
        elif field == "retry" and value.isdigit() and self._on_retry:
            self._on_retry(int(value) / 1000)

    def _dispatch(self) -> None:
        if self._event_id is not None:
            self.last_event_id = self._event_id
        if self._data:
            self._on_event(SseEvent(self._event_type or "message", "\n".join(self._data), self.last_event_id))
        self._event_type = ""
        self._data = []
        self._event_id = None
