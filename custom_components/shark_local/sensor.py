"""Battery level and current problem."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SharkConfigEntry, SharkCoordinator
from .entity import SharkEntity
from .problems import describe

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SharkConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors."""
    async_add_entities(
        [SharkBattery(entry.runtime_data), SharkProblem(entry.runtime_data)]
    )


class SharkBattery(SharkEntity, SensorEntity):
    """Battery level."""

    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: SharkCoordinator) -> None:
        """Set up the sensor."""
        super().__init__(coordinator, "battery")

    @property
    def native_value(self) -> int | None:
        """Battery level in percent."""
        return self.coordinator.data.battery


class SharkProblem(SharkEntity, SensorEntity):
    """What is wrong, in words, for use in notifications."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "problem"

    def __init__(self, coordinator: SharkCoordinator) -> None:
        """Set up the sensor."""
        super().__init__(coordinator, "problem")

    @property
    def native_value(self) -> str:
        """The current problem."""
        coordinator = self.coordinator
        return describe(coordinator.data.errors, lost=coordinator.is_lost)
