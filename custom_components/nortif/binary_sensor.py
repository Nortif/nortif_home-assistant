"""Per Drive: connected to Nortif Control."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import DriveData, NortifConfigEntry, NortifStationCoordinator
from .entity import NortifDriveEntity, add_drive_entities

PARALLEL_UPDATES = 0


class NortifOnlineSensor(NortifDriveEntity, BinarySensorEntity):
    """On while the Drive is connected to Nortif Control."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "online"
    _needs_online = False

    def __init__(self, coordinator: NortifStationCoordinator, drive: DriveData) -> None:
        """One per Drive."""
        super().__init__(coordinator, drive, "online")

    @property
    def is_on(self) -> bool | None:
        """The Drive is online."""
        drive = self.drive
        return drive.online if drive is not None else None


async def async_setup_entry(
    hass: HomeAssistant, entry: NortifConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """One per Drive."""
    add_drive_entities(entry, async_add_entities, lambda c, d: [NortifOnlineSensor(c, d)])
