"""Shows whether the vacuum is charging."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SharkConfigEntry, SharkCoordinator
from .entity import SharkEntity
from .protocol import State

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SharkConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the charging sensor."""
    async_add_entities([SharkCharging(entry.runtime_data)])


class SharkCharging(SharkEntity, BinarySensorEntity):
    """On while the battery is charging. Off once it is full."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: SharkCoordinator) -> None:
        """Set up the sensor."""
        super().__init__(coordinator, "charging")

    @property
    def is_on(self) -> bool:
        """Whether the vacuum is charging."""
        return self.coordinator.data.state == State.CHARGING
