"""Data of one Nortif station: its Drives, their configuration and live state."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import NortifApiError, NortifClient
from .commands import DriveCommander
from .const import DOMAIN, FALLBACK_INTERVAL
from .live import STOPPED_STATES, LinkState, StationStream

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class DriveData:
    """What the integration knows about one Drive."""

    id: str
    uid: str
    name: str | None = None
    fw_version: str | None = None
    hw_rev: str | None = None
    online: bool = False
    config: dict[str, Any] = field(default_factory=dict)
    telemetry: dict[str, Any] | None = None
    last_command: dict[str, Any] | None = None

    @property
    def title(self) -> str:
        """The Drive's name, or its UID when it has none."""
        return self.name or self.uid

    def rotators(self) -> list[dict[str, Any]]:
        """Enabled rotators of the configuration (ch, name, role, limits, bidirectional)."""
        items = self.config.get("rotators")
        return [r for r in items if isinstance(r, dict) and r.get("enabled", True)] if isinstance(items, list) else []

    def presets(self) -> list[dict[str, Any]]:
        """Presets of the configuration (id, name, targets or follow)."""
        items = self.config.get("presets")
        return [p for p in items if isinstance(p, dict) and p.get("id")] if isinstance(items, list) else []

    def rotator_state(self, ch: int) -> dict[str, Any] | None:
        """Telemetry of one rotator: state, position_deg, target_deg."""
        items = (self.telemetry or {}).get("rotators")
        if not isinstance(items, list):
            return None
        return next((r for r in items if isinstance(r, dict) and r.get("ch") == ch), None)


@dataclass(slots=True)
class StationData:
    """A station and its Drives."""

    id: str
    name: str
    callsign: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    drives: dict[str, DriveData] = field(default_factory=dict)


def _drive_from(device: dict[str, Any]) -> DriveData:
    return DriveData(
        id=device["id"],
        uid=str(device.get("uid") or device["id"]),
        online=device.get("online") is True,
        fw_version=device.get("fw_version"),
        hw_rev=device.get("hw_rev"),
    )


class NortifStationCoordinator(DataUpdateCoordinator[StationData]):
    """Loads a station once, then follows its live stream; reads the state every 30 s only while the stream is down."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: NortifClient, station_id: str) -> None:
        """Prepare the coordinator; `async_config_entry_first_refresh` loads the station."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} station {station_id}",
            update_interval=None,
            always_update=True,
        )
        self.client = client
        self.station_id = station_id
        self.stream = StationStream(client, station_id, self._on_event, self._on_link)
        self._loaded = False
        self._reloads: dict[str, asyncio.TimerHandle] = {}
        self._commanders: dict[str, DriveCommander] = {}

    def commander(self, drive_id: str) -> DriveCommander:
        """The command sender of one Drive of the station (one shaper per Drive)."""
        commander = self._commanders.get(drive_id)
        if commander is None:
            commander = self._commanders[drive_id] = DriveCommander(self.hass, self, drive_id)
        return commander

    # ------------------------------------------------------------------------------------------- loading and polling

    async def _async_update_data(self) -> StationData:
        try:
            if not self._loaded:
                data = await self._load_all()
                self._loaded = True
                return data
            # Fallback while the live stream is down: read the state of every Drive.
            for drive in list(self.data.drives.values()):
                self._apply_state(drive, await self.client.device_state(drive.id))
        except NortifApiError as err:
            if err.status == HTTPStatus.UNAUTHORIZED:
                raise ConfigEntryAuthFailed(str(err)) from err
            raise UpdateFailed(str(err)) from err
        return self.data

    async def _load_all(self) -> StationData:
        station = await self.client.station(self.station_id)
        data = StationData(
            id=self.station_id,
            name=str(station.get("name") or station.get("callsign") or self.station_id),
            callsign=station.get("callsign"),
            latitude=station.get("latitude"),
            longitude=station.get("longitude"),
        )
        for device in await self.client.station_devices(self.station_id):
            if device.get("type") != "drive" or device.get("revoked"):
                continue
            drive = _drive_from(device)
            await self._load_drive(drive)
            data.drives[drive.id] = drive
        return data

    async def _load_drive(self, drive: DriveData) -> None:
        detail = await self.client.device(drive.id)
        drive.name = detail.get("name") or drive.name
        drive.fw_version = detail.get("fw_version") or drive.fw_version
        drive.hw_rev = detail.get("hw_rev") or drive.hw_rev
        drive.online = detail.get("online") is True
        drive.config = detail.get("config") if isinstance(detail.get("config"), dict) else {}
        self._apply_state(drive, await self.client.device_state(drive.id))

    @staticmethod
    def _apply_state(drive: DriveData, state: dict[str, Any]) -> None:
        drive.online = state.get("online") is True
        if state.get("fw_version"):
            drive.fw_version = state["fw_version"]
        if isinstance(state.get("telemetry"), dict):
            drive.telemetry = state["telemetry"]

    # ------------------------------------------------------------------------------------------------- live stream

    def start_stream(self) -> None:
        """Open the live stream (called once the first refresh succeeded)."""
        self.stream.start(
            lambda coro, name: self.config_entry.async_create_background_task(self.hass, coro, name, eager_start=False)
        )

    async def async_shutdown(self) -> None:
        """Close the live stream and cancel pending reloads."""
        for handle in self._reloads.values():
            handle.cancel()
        self._reloads.clear()
        for commander in self._commanders.values():
            commander.close()
        self._commanders.clear()
        await self.stream.stop()
        await super().async_shutdown()

    @callback
    def _on_link(self, link: LinkState, error: str | None) -> None:
        if link == LinkState.LIVE:
            self.update_interval = None
            _LOGGER.debug("Live stream of station %s is live", self.station_id)
        elif link == LinkState.UNAUTHORIZED:
            self.update_interval = None
            self.config_entry.async_start_reauth(self.hass)
        elif link in STOPPED_STATES:
            self.update_interval = None
            _LOGGER.warning("Live stream of station %s stopped: %s", self.station_id, error)
        elif link != LinkState.CONNECTING and self.update_interval is None:
            # Read the state every 30 s until the stream is back.
            self.update_interval = FALLBACK_INTERVAL
            self._schedule_refresh()
        if self.data is not None:
            self.async_update_listeners()

    @callback
    def _on_event(self, event: str, data: dict[str, Any]) -> None:
        device_id = data.get("device_id")
        if not isinstance(device_id, str) or self.data is None:
            return
        drive = self.data.drives.get(device_id)
        if event == "removed":
            if self.data.drives.pop(device_id, None) is not None:
                self._remove_device(device_id)
                self.async_set_updated_data(self.data)
            return
        if drive is None:
            # A Drive that joined the station: load the station again.
            if event == "status":
                self._schedule_reload("__station__")
            return
        if event == "status":
            drive.online = data.get("online") is True
            if "fw_version" in data:
                drive.fw_version = data["fw_version"]
        elif event == "state":
            if isinstance(data.get("state"), dict):
                drive.telemetry = data["state"]
        elif event == "command":
            if isinstance(data.get("command"), dict):
                drive.last_command = data["command"]
        elif event == "config":
            self._schedule_reload(device_id)
            return
        else:
            return
        self.async_set_updated_data(self.data)

    @callback
    def _remove_device(self, drive_id: str) -> None:
        """A Drive left the station: remove its device (and entities) from this config entry."""
        commander = self._commanders.pop(drive_id, None)
        if commander is not None:
            commander.close()
        registry = dr.async_get(self.hass)
        device = registry.async_get_device_by_identifier((DOMAIN, drive_id), self.config_entry.entry_id)
        if device is not None:
            registry.async_remove_device(device.id)

    @callback
    def _schedule_reload(self, key: str) -> None:
        """Read a Drive's detail (or the whole station) again, at most once per second."""
        if key in self._reloads:
            return

        @callback
        def run() -> None:
            self._reloads.pop(key, None)
            self.config_entry.async_create_background_task(
                self.hass, self._reload(key), f"nortif reload {key}", eager_start=False
            )

        self._reloads[key] = self.hass.loop.call_later(1.0, run)

    async def _reload(self, key: str) -> None:
        try:
            if key == "__station__":
                fresh = await self._load_all()
                for drive_id, drive in fresh.drives.items():
                    old = self.data.drives.get(drive_id)
                    if old is not None and old.last_command is not None:
                        drive.last_command = old.last_command
                for gone in set(self.data.drives) - set(fresh.drives):
                    self._remove_device(gone)
                self.async_set_updated_data(fresh)
                return
            drive = self.data.drives.get(key)
            if drive is not None:
                await self._load_drive(drive)
                self.async_set_updated_data(self.data)
        except NortifApiError as err:
            _LOGGER.debug("Reloading %s of station %s failed: %s", key, self.station_id, err)


@dataclass(slots=True)
class NortifRuntimeData:
    """What one config entry holds while it is loaded."""

    client: NortifClient
    stations: dict[str, NortifStationCoordinator]


type NortifConfigEntry = ConfigEntry[NortifRuntimeData]
