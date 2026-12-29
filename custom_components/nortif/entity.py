"""Entities of a Drive: one device per Drive, entities added as Drives and rotators appear."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import DriveData, NortifConfigEntry, NortifStationCoordinator


def rotator_key(drive: DriveData, rotator: dict[str, Any]) -> tuple[str, dict[str, str]]:
    """Translation key prefix and placeholders of a rotator: by its role, or its name when the role is not unique."""
    role = str(rotator.get("role") or "")
    same_role = [r for r in drive.rotators() if r.get("role") == role]
    if role in ("azimuth", "elevation") and len(same_role) == 1:
        return role, {}
    return "rotator", {"name": str(rotator.get("name") or f"{rotator.get('ch')}")}


class NortifDriveEntity(CoordinatorEntity[NortifStationCoordinator]):
    """An entity of one Drive, unavailable while the Drive is offline (`_needs_online`)."""

    _attr_has_entity_name = True
    _needs_online = True

    def __init__(self, coordinator: NortifStationCoordinator, drive: DriveData, key: str) -> None:
        """Unique ID `<drive id>_<key>`; the device is the Drive."""
        super().__init__(coordinator)
        self.drive_id = drive.id
        self._attr_unique_id = f"{drive.id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, drive.id)},
            name=drive.title,
            manufacturer="Nortif",
            model="Drive",
            serial_number=drive.uid,
            sw_version=drive.fw_version,
            hw_version=drive.hw_rev,
        )

    @property
    def drive(self) -> DriveData | None:
        """The Drive's current data, None once it left the station."""
        return self.coordinator.data.drives.get(self.drive_id)

    @property
    def available(self) -> bool:
        """The station is readable, the Drive is in it and, for most entities, online."""
        drive = self.drive
        return super().available and drive is not None and (drive.online or not self._needs_online)


def add_drive_entities(
    entry: NortifConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    build: Callable[[NortifStationCoordinator, DriveData], Iterable[Entity]],
) -> None:
    """Add the entities `build` makes for every Drive, now and whenever a station gains a Drive or a rotator."""
    for coordinator in entry.runtime_data.stations.values():
        known: set[str] = set()

        @callback
        def add_new(coordinator: NortifStationCoordinator = coordinator, known: set[str] = known) -> None:
            new = [
                entity
                for drive in coordinator.data.drives.values()
                for entity in build(coordinator, drive)
                if entity.unique_id not in known
            ]
            known.update(str(entity.unique_id) for entity in new)
            if new:
                async_add_entities(new)

        add_new()
        entry.async_on_unload(coordinator.async_add_listener(add_new))
