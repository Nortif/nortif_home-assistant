"""Per rotator: position, state and target."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import DEGREE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import DriveData, NortifConfigEntry, NortifStationCoordinator
from .entity import NortifDriveEntity, add_drive_entities, rotator_key

PARALLEL_UPDATES = 0

ROTATOR_STATES = ["idle", "moving_cw", "moving_ccw", "stopping", "fault"]


class NortifRotatorSensor(NortifDriveEntity, SensorEntity):
    """One value of one rotator's telemetry."""

    field: str

    def __init__(
        self, coordinator: NortifStationCoordinator, drive: DriveData, rotator: dict[str, Any], kind: str
    ) -> None:
        """`kind` is position, state or target."""
        self.ch = int(rotator["ch"])
        super().__init__(coordinator, drive, f"ch{self.ch}_{kind}")
        prefix, placeholders = rotator_key(drive, rotator)
        self._attr_translation_key = f"{prefix}_{kind}"
        self._attr_translation_placeholders = placeholders

    def _rotator(self) -> dict[str, Any] | None:
        drive = self.drive
        return drive.rotator_state(self.ch) if drive is not None else None

    @property
    def available(self) -> bool:
        """The rotator is still enabled in the Drive's configuration."""
        drive = self.drive
        return super().available and drive is not None and any(r.get("ch") == self.ch for r in drive.rotators())


class NortifAngleSensor(NortifRotatorSensor):
    """Position or target of a rotator, in degrees."""

    _attr_native_unit_of_measurement = DEGREE
    _attr_suggested_display_precision = 1

    def __init__(
        self, coordinator: NortifStationCoordinator, drive: DriveData, rotator: dict[str, Any], kind: str
    ) -> None:
        """Position (`position_deg`, a measurement) or target (`target_deg`, none while idle)."""
        super().__init__(coordinator, drive, rotator, kind)
        self.field = f"{kind}_deg"
        if kind == "position":
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> float | None:
        """The angle, rounded to 0.1 degree."""
        value = (self._rotator() or {}).get(self.field)
        return round(float(value), 1) if isinstance(value, int | float) else None


class NortifStateSensor(NortifRotatorSensor):
    """What a rotator does: idle, moving clockwise or counter-clockwise, stopping, fault."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ROTATOR_STATES

    @property
    def native_value(self) -> str | None:
        """One of the five states."""
        value = (self._rotator() or {}).get("state")
        return value if value in ROTATOR_STATES else None


def _build(coordinator: NortifStationCoordinator, drive: DriveData) -> list[NortifRotatorSensor]:
    entities: list[NortifRotatorSensor] = []
    for rotator in drive.rotators():
        if not isinstance(rotator.get("ch"), int):
            continue
        entities.append(NortifAngleSensor(coordinator, drive, rotator, "position"))
        entities.append(NortifStateSensor(coordinator, drive, rotator, "state"))
        entities.append(NortifAngleSensor(coordinator, drive, rotator, "target"))
    return entities


async def async_setup_entry(
    hass: HomeAssistant, entry: NortifConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Sensors of every rotator of every Drive."""
    add_drive_entities(entry, async_add_entities, _build)
