"""The command shaper (same cases as the shaper tests of @nortif/node-red)."""

from __future__ import annotations

import pytest

from custom_components.nortif.shaper import (
    Expired,
    Idle,
    Rotate,
    Send,
    Shaper,
    ShaperConfig,
    Stop,
    azimuth_diff,
)


def _target(result: object) -> dict[str, float]:
    assert isinstance(result, Send)
    assert isinstance(result.action, Rotate)
    return result.action.target


def test_first_move_at_once_with_time_left() -> None:
    """The first move goes out at once and carries the time left before its deadline."""
    s = Shaper()
    assert s.request_move({"az": 90}, 0) == "queued"
    assert s.poll(3) == Send(Rotate({"az": 90}, 7, 0))


def test_deadband_while_under_way() -> None:
    """A target within the dead band of a move under way is merged; a farther one is queued."""
    s = Shaper()
    s.request_move({"az": 90}, 0)
    s.poll(0)
    assert s.request_move({"az": 90.5}, 3) == "merged"
    assert s.request_move({"az": 95}, 3) == "queued"


def test_deadband_across_north() -> None:
    """The dead band is measured across north."""
    assert azimuth_diff(359.6, 0.2) == pytest.approx(0.6)
    s = Shaper()
    s.request_move({"az": 359.6}, 0)
    s.poll(0)
    assert s.request_move({"az": 0.2}, 1) == "merged"


def test_elevation_alone() -> None:
    """An elevation goes out alone."""
    s = Shaper()
    assert s.request_move({"el": 30}, 0) == "queued"
    assert _target(s.poll(0)) == {"el": 30}


def test_merge_axis_by_axis() -> None:
    """An azimuth then an elevation go out together; a later azimuth replaces only the azimuth."""
    s = Shaper(ShaperConfig(min_interval=2))
    s.request_move({"az": 10}, 0)
    s.poll(0)
    s.request_move({"az": 120}, 0.1)
    s.request_move({"el": 30}, 0.2)
    assert s.poll(1) == Idle()
    assert _target(s.poll(2)) == {"az": 120, "el": 30}
    s.request_move({"az": 200, "el": 40}, 2.1)
    s.request_move({"az": 210}, 2.2)
    assert _target(s.poll(4)) == {"az": 210, "el": 40}


def test_deadband_per_named_axis() -> None:
    """The dead band applies to the axes a target names."""
    s = Shaper()
    s.request_move({"az": 120, "el": 30}, 0)
    s.poll(0)
    assert s.request_move({"el": 30.4}, 1) == "merged"
    assert s.request_move({"az": 120.5}, 1) == "merged"
    assert s.request_move({"el": 35}, 1) == "queued"


def test_latest_move_wins() -> None:
    """One move per interval: the latest target is sent."""
    s = Shaper(ShaperConfig(min_interval=2))
    s.request_move({"az": 10}, 0)
    assert isinstance(s.poll(0), Send)
    s.request_move({"az": 20}, 0.1)
    s.request_move({"az": 30}, 0.2)
    assert s.poll(1) == Idle()
    assert s.next_wake(1) == 2
    assert _target(s.poll(2)) == {"az": 30}


def test_stop_first() -> None:
    """Stop goes first and clears the pending move."""
    s = Shaper()
    s.request_move({"az": 10}, 0)
    s.poll(0)
    s.request_move({"az": 50}, 0.1)
    s.request_stop()
    assert s.poll(0.2) == Send(Stop())
    assert s.poll(5) == Idle()


def test_deadline() -> None:
    """A move past its deadline is dropped, never sent late."""
    s = Shaper(ShaperConfig(deadline=10))
    s.request_move({"az": 10}, 0)
    s.poll(0)
    s.request_move({"az": 50}, 1)
    s.rate_limited(Rotate({"az": 60}, 10, 1), 30, 1)
    assert s.poll(11) == Expired({"az": 50})


def test_429_retry() -> None:
    """A rate-limited move is sent again after Retry-After."""
    s = Shaper()
    s.request_move({"az": 10}, 0)
    r = s.poll(0)
    assert isinstance(r, Send)
    s.rate_limited(r.action, 3, 0)
    assert s.poll(2) == Idle()
    assert _target(s.poll(3)) == {"az": 10}


def test_429_replaced() -> None:
    """A newer move replaces a rate-limited one."""
    s = Shaper()
    s.request_move({"az": 10}, 0)
    r = s.poll(0)
    assert isinstance(r, Send)
    s.request_move({"az": 80}, 0.5)
    s.rate_limited(r.action, 3, 0.5)
    assert _target(s.poll(3.5)) == {"az": 80}


def test_stop_during_back_off() -> None:
    """Stop goes out at once even during a 429 back-off."""
    s = Shaper()
    s.request_move({"az": 10}, 0)
    r = s.poll(0)
    assert isinstance(r, Send)
    s.rate_limited(r.action, 30, 0)
    s.request_stop()
    assert s.poll(1) == Send(Stop())


def test_stop_rate_limited() -> None:
    """A rate-limited stop is sent again after Retry-After."""
    s = Shaper()
    s.request_stop()
    r = s.poll(0)
    assert r == Send(Stop())
    s.rate_limited(r.action, 2, 0)
    assert s.next_wake(0) == 2
    assert s.poll(1) == Idle()
    assert s.poll(2) == Send(Stop())


def test_repeat_after_deadline() -> None:
    """A repeated target is sent again once the deadline passed and the rotator is not there."""
    s = Shaper()
    s.request_move({"az": 10}, 0)
    s.poll(0)
    assert s.request_move({"az": 10}, 20, {"az": 200}) == "queued"
    s2 = Shaper()
    s2.request_move({"az": 10}, 0)
    s2.poll(0)
    assert s2.request_move({"az": 10}, 20, {"az": 10.2}) == "merged"


def test_cancel_move() -> None:
    """A preset drops the pending move and the last target."""
    s = Shaper()
    s.request_move({"az": 10}, 0)
    s.poll(0)
    s.request_move({"az": 50}, 0.5)
    s.cancel_move()
    assert s.next_wake(1) is None
    assert s.request_move({"az": 10}, 1) == "queued"
