"""Commands to one Drive: moves through the shaper, Stop first, presets and clear fault at once."""

from __future__ import annotations

import asyncio
import logging
import math
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .api import NortifApiError
from .const import DOMAIN
from .shaper import Expired, Rotate, Send, Shaper, Stop, Target

if TYPE_CHECKING:
    from .coordinator import DriveData, NortifStationCoordinator

_LOGGER = logging.getLogger(__name__)

# Waiting time after a 429 without Retry-After.
DEFAULT_RETRY_AFTER = 5.0
MAX_ELEVATION = 180.0


def command_error(err: NortifApiError) -> HomeAssistantError:
    """A translated error for an answer of Nortif Control to a command; never contains the token."""
    if err.status == HTTPStatus.FORBIDDEN:
        key = "forbidden"
    elif err.status == HTTPStatus.UNAUTHORIZED:
        key = "invalid_auth"
    elif err.code == "device_offline":
        key = "device_offline"
    elif err.status == HTTPStatus.TOO_MANY_REQUESTS:
        key = "rate_limited"
    elif err.status == 0 or err.status >= HTTPStatus.INTERNAL_SERVER_ERROR:
        key = "cannot_connect"
    else:
        return HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="command_refused",
            translation_placeholders={"code": err.code, "message": str(err)},
        )
    return HomeAssistantError(translation_domain=DOMAIN, translation_key=key)


def axis_channels(drive: DriveData) -> dict[str, int]:
    """Channel of the azimuth (`az`) and elevation (`el`) rotators, by their role in the Drive's configuration."""
    channels: dict[str, int] = {}
    rotators = drive.rotators()
    for rotator in rotators:
        axis = {"azimuth": "az", "elevation": "el"}.get(str(rotator.get("role")))
        if axis is not None and axis not in channels and isinstance(rotator.get("ch"), int):
            channels[axis] = rotator["ch"]
    if "az" not in channels:
        # A rotator without a known role turns like an azimuth rotator.
        other = next(
            (r["ch"] for r in rotators if isinstance(r.get("ch"), int) and r["ch"] != channels.get("el")), None
        )
        if other is not None:
            channels["az"] = other
    return channels


class DriveCommander:
    """Sends the commands of one Drive; a move waits in the shaper when the interval or a 429 holds it back."""

    def __init__(self, hass: HomeAssistant, coordinator: NortifStationCoordinator, drive_id: str) -> None:
        """Commands for `drive_id` of the coordinator's station."""
        self.hass = hass
        self.coordinator = coordinator
        self.drive_id = drive_id
        self.shaper = Shaper()
        self._timer: asyncio.TimerHandle | None = None
        self._sending = False
        self._closed = False
        self._one_per_rotator = False

    # ------------------------------------------------------------------------------------------------- requests

    def _drive(self) -> DriveData:
        drive = self.coordinator.data.drives.get(self.drive_id) if self.coordinator.data else None
        if drive is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_device")
        return drive

    def _position(self, drive: DriveData, channels: dict[str, int]) -> Target | None:
        position: Target = {}
        for axis, ch in channels.items():
            value = (drive.rotator_state(ch) or {}).get("position_deg")
            if isinstance(value, int | float):
                position[axis] = float(value)
        return position or None

    async def rotate(self, azimuth: float | None = None, elevation: float | None = None) -> None:
        """Move to an azimuth, an elevation or both; sent at once when allowed, otherwise when the shaper says."""
        drive = self._drive()
        channels = axis_channels(drive)
        target: Target = {}
        if azimuth is not None:
            if not math.isfinite(azimuth) or "az" not in channels:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_azimuth")
            # An azimuth outside 0-360 is the same direction: -10 is 350.
            target["az"] = round(azimuth % 360, 2)
        if elevation is not None:
            if "el" not in channels:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_elevation")
            if not math.isfinite(elevation) or not 0 <= elevation <= MAX_ELEVATION:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="bad_elevation")
            target["el"] = round(elevation, 2)
        if not target:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_target")
        now = self.hass.loop.time()
        self.shaper.request_move(target, now, self._position(drive, channels))
        wake = self.shaper.next_wake(now)
        if not self._sending and wake is not None and wake <= now:
            self._cancel_timer()
            await self._tick(raise_errors=True)
        else:
            self._schedule()

    async def stop(self) -> None:
        """Stop every rotator of the Drive, before any pending move."""
        self._drive()
        self.shaper.request_stop()
        if self._sending:
            # Goes out as soon as the command being sent is answered.
            return
        self._cancel_timer()
        await self._tick(raise_errors=True)

    async def goto_preset(self, preset_id: str) -> None:
        """Send the Drive to a preset; drops a pending move."""
        self._drive()
        self.shaper.cancel_move()
        await self._send_now({"name": "goto_preset", "args": {"preset": preset_id}})

    async def clear_fault(self) -> None:
        """Clear the fault of every rotator of the Drive."""
        self._drive()
        await self._send_now({"name": "clear_fault", "args": {}})

    @callback
    def close(self) -> None:
        """Forget pending moves; nothing is sent afterwards."""
        self._closed = True
        self._cancel_timer()

    # ------------------------------------------------------------------------------------------------- sending

    async def _post(self, command: dict[str, Any]) -> dict[str, Any]:
        try:
            return await self.coordinator.client.send_command(self.drive_id, command)
        except NortifApiError as err:
            if err.status == HTTPStatus.UNAUTHORIZED:
                self.coordinator.config_entry.async_start_reauth(self.hass)
            raise

    async def _send_now(self, command: dict[str, Any]) -> None:
        try:
            await self._post(command)
        except NortifApiError as err:
            raise command_error(err) from None

    def _commands(self, action: Stop | Rotate) -> list[dict[str, Any]]:
        """The commands of an action: one, or one per rotator when the Drive cannot move both in one command."""
        if isinstance(action, Stop):
            return [{"name": "stop", "args": {}}]
        channels = axis_channels(self._drive())
        targets = [{"ch": channels[axis], "deg": deg} for axis, deg in action.target.items() if axis in channels]
        if len(targets) > 1 and not self._one_per_rotator:
            return [{"name": "rotate", "args": {"targets": targets}, "expires_in_s": action.expires_in_s}]
        return [{"name": "rotate", "args": t, "expires_in_s": action.expires_in_s} for t in targets]

    async def _send_action(self, action: Stop | Rotate) -> None:
        commands = self._commands(action)
        try:
            for command in commands:
                await self._post(command)
        except NortifApiError as err:
            # Drive firmware before 0.1.54 answers 409 to `targets`: send one rotate per rotator from now on.
            if (
                err.status != HTTPStatus.CONFLICT
                or err.code == "device_offline"
                or "targets" not in commands[0]["args"]
            ):
                raise
            _LOGGER.debug("Drive %s cannot move both rotators in one command; sending one per rotator", self.drive_id)
            self._one_per_rotator = True
            for command in self._commands(action):
                await self._post(command)

    async def _tick(self, *, raise_errors: bool = False) -> None:
        if self._closed or self._sending:
            return
        result = self.shaper.poll(self.hass.loop.time())
        if isinstance(result, Expired):
            _LOGGER.warning(
                "A move of %s to %s was dropped: it could not be sent before its deadline",
                self.drive_id,
                result.target,
            )
        if not isinstance(result, Send):
            self._schedule()
            return
        action = result.action
        self._sending = True
        try:
            await self._send_action(action)
        except NortifApiError as err:
            if err.status == HTTPStatus.TOO_MANY_REQUESTS:
                # Sent again after Retry-After, unless a newer move replaced it.
                self.shaper.rate_limited(action, err.retry_after or DEFAULT_RETRY_AFTER, self.hass.loop.time())
                _LOGGER.debug("Command for %s rate limited, retrying in %s s", self.drive_id, err.retry_after)
            elif raise_errors:
                raise command_error(err) from None
            else:
                _LOGGER.warning("Command for %s failed: %s", self.drive_id, err)
        finally:
            self._sending = False
            self._schedule()

    def _cancel_timer(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    @callback
    def _schedule(self) -> None:
        self._cancel_timer()
        if self._closed or self._sending:
            return
        wake = self.shaper.next_wake(self.hass.loop.time())
        if wake is None:
            return

        @callback
        def run() -> None:
            self._timer = None
            self.coordinator.config_entry.async_create_background_task(
                self.hass, self._tick(), f"nortif command {self.drive_id}", eager_start=False
            )

        self._timer = self.hass.loop.call_at(wake, run)
