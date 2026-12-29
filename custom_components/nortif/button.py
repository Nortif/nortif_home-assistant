"""Per Drive: Stop."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import DriveData, NortifConfigEntry, NortifStationCoordinator
from .entity import NortifDriveEntity, add_drive_entities

PARALLEL_UPDATES = 0


class NortifStopButton(NortifDriveEntity, ButtonEntity):
    """Stops every rotator of the Drive, before any pending move."""

    _attr_translation_key = "stop"

    def __init__(self, coordinator: NortifStationCoordinator, drive: DriveData) -> None:
        """One per Drive."""
        super().__init__(coordinator, drive, "stop")

    async def async_press(self) -> None:
        """Send stop."""
        await self.coordinator.commander(self.drive_id).stop()


async def async_setup_entry(
    hass: HomeAssistant, entry: NortifConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """One per Drive."""
    add_drive_entities(entry, async_add_entities, lambda c, d: [NortifStopButton(c, d)])
