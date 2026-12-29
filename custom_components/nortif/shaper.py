"""Command shaper: turns a stream of moves into few, timely API commands.

A port of the shaper of @nortif/node-red (same rules as the Station Bridge), one per Drive:
- Merge: a new target replaces a pending one, axis by axis, so an azimuth and an elevation picked within the
  interval go out together. A target within the dead band of the last one sent is dropped while that move can still
  be under way (within its deadline) or when the live position shows the rotator is there; otherwise it is sent
  again, so a move the Drive did not make is not lost.
- Rate: at most one move per `min_interval`, so a token stays within 60 commands a minute.
- Stop first: a stop clears any pending move and goes out at once, ignoring the interval and a 429 back-off.
- Deadline: a move older than `deadline` is dropped, never sent late; the command carries the time left as
  `expires_in_s`, so the Drive refuses it too if it arrives late.
- 429: after Retry-After the shaper sends again; a refused move is retried unless a newer one replaced it.

Pure state machine: the caller passes the time (seconds) and calls `poll` at `next_wake()`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

# A target: azimuth ("az"), elevation ("el"), or both; at least one is set.
type Target = dict[str, float]


@dataclass(frozen=True, slots=True)
class ShaperConfig:
    """Dead band in degrees, interval and deadline in seconds."""

    deadband_deg: float = 1.0
    min_interval: float = 2.0
    deadline: float = 10.0


@dataclass(frozen=True, slots=True)
class Stop:
    """Stop every rotator."""


@dataclass(frozen=True, slots=True)
class Rotate:
    """Move to `target`; `expires_in_s` is the time left before the deadline."""

    target: Target = field(hash=False)
    expires_in_s: int
    requested_at: float


type Action = Stop | Rotate


@dataclass(frozen=True, slots=True)
class Send:
    """Send this action now."""

    action: Action


@dataclass(frozen=True, slots=True)
class Expired:
    """A move that missed its deadline and was dropped."""

    target: Target = field(hash=False)


@dataclass(frozen=True, slots=True)
class Idle:
    """Nothing to send now."""


type PollResult = Send | Expired | Idle


def azimuth_diff(a: float, b: float) -> float:
    """Smallest angle between two azimuths."""
    d = abs(a - b) % 360
    return 360 - d if d > 180 else d  # noqa: PLR2004


@dataclass(slots=True)
class _Pending:
    target: Target
    at: float


class Shaper:
    """The rules above, for one Drive."""

    def __init__(self, config: ShaperConfig | None = None) -> None:
        """Start with nothing pending."""
        self.cfg = config or ShaperConfig()
        self.pending: _Pending | None = None
        self.stop_pending = False
        self.stop_not_before: float | None = None
        self.last_target: _Pending | None = None
        self.last_sent_at: float | None = None
        self.blocked_until: float | None = None

    def near(self, a: Target, b: Target) -> bool:
        """Every axis of `a` is set in `b` and within the dead band of it."""
        if "az" in a and ("az" not in b or azimuth_diff(a["az"], b["az"]) >= self.cfg.deadband_deg):
            return False
        return not ("el" in a and ("el" not in b or abs(a["el"] - b["el"]) >= self.cfg.deadband_deg))

    def request_move(self, target: Target, now: float, position: Target | None = None) -> Literal["queued", "merged"]:
        """Ask for a target; `position` is the rotator's live position, if known."""
        last = self.last_target
        repeat = (
            last is not None
            and self.near(target, last.target)
            and (now - last.at < self.cfg.deadline or (position is not None and self.near(target, position)))
        )
        if self.pending is None and not self.stop_pending and repeat:
            return "merged"
        # Axis by axis: the new target's axes replace the pending ones, the others stay.
        merged = dict(self.pending.target) if self.pending is not None else {}
        merged.update(target)
        self.pending = _Pending(merged, now)
        return "queued"

    def request_stop(self) -> None:
        """Ask to stop: drops any pending move."""
        self.pending = None
        self.last_target = None
        self.stop_pending = True

    def cancel_move(self) -> None:
        """Another command (a preset) moves the rotator: drop the pending move and forget the last target."""
        self.pending = None
        self.last_target = None

    def poll(self, now: float) -> PollResult:
        """What to send at `now`, if anything."""
        if self.stop_pending and (self.stop_not_before is None or now >= self.stop_not_before):
            self.stop_pending = False
            self.stop_not_before = None
            self.last_sent_at = now
            return Send(Stop())
        pending = self.pending
        if pending is None:
            return Idle()
        age = now - pending.at
        if age >= self.cfg.deadline:
            self.pending = None
            return Expired(pending.target)
        not_before = self.not_before()
        if self.stop_pending or (not_before is not None and now < not_before):
            return Idle()
        self.pending = None
        self.last_target = _Pending(pending.target, now)
        self.last_sent_at = now
        left = math.ceil(self.cfg.deadline - age)
        return Send(Rotate(pending.target, min(60, max(1, left)), pending.at))

    def rate_limited(self, action: Action, retry_after: float, now: float) -> None:
        """Nortif Control answered 429 to `action`: wait `retry_after` seconds, then send again unless replaced."""
        until = now + retry_after
        if isinstance(action, Stop):
            if self.pending is None:
                self.stop_pending = True
                self.stop_not_before = until
            return
        self.blocked_until = until
        self.last_target = None
        if self.pending is None and not self.stop_pending:
            self.pending = _Pending(action.target, action.requested_at)

    def next_wake(self, now: float) -> float | None:
        """When `poll` should be called next, or None when there is nothing to do."""
        if self.stop_pending:
            return self.stop_not_before if self.stop_not_before is not None else now
        if self.pending is None:
            return None
        not_before = self.not_before()
        at = self.pending.at
        return at if not_before is None else min(not_before, at + self.cfg.deadline)

    def not_before(self) -> float | None:
        """Earliest time the next move may go out, None when it may go out at once."""
        interval = None if self.last_sent_at is None else self.last_sent_at + self.cfg.min_interval
        if interval is not None and self.blocked_until is not None:
            return max(interval, self.blocked_until)
        return interval if interval is not None else self.blocked_until
