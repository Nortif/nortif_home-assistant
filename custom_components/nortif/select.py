"""Per Drive: send it to one of its presets."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import DriveData, NortifConfigEntry, NortifStationCoordinator
from .entity import NortifDriveEntity, add_drive_entities
from .presets import current_preset, find_preset, preset_labels

PARALLEL_UPDATES = 0


class NortifPresetSelect(NortifDriveEntity, SelectEntity):
    """The Drive's presets; choosing one sends the antenna there."""

    _attr_translation_key = "preset"

    def __init__(self, coordinator: NortifStationCoordinator, drive: DriveData) -> None:
        """One per Drive."""
        super().__init__(coordinator, drive, "preset")

    @property
    def options(self) -> list[str]:
        """Preset names, as in Nortif Control."""
        drive = self.drive
        return list(preset_labels(drive).values()) if drive is not None else []

    @property
    def current_option(self) -> str | None:
        """The preset the antenna is at, if any."""
        drive = self.drive
        if drive is None:
            return None
        current = current_preset(drive)
        return preset_labels(drive).get(current) if current is not None else None

    async def async_select_option(self, option: str) -> None:
        """Send the Drive to the preset."""
        drive = self.drive
        preset_id = find_preset(drive, option) if drive is not None else None
        if preset_id is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="unknown_preset", translation_placeholders={"preset": option}
            )
        await self.coordinator.commander(self.drive_id).goto_preset(preset_id)


async def async_setup_entry(
    hass: HomeAssistant, entry: NortifConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """One per Drive."""
    add_drive_entities(entry, async_add_entities, lambda c, d: [NortifPresetSelect(c, d)])
