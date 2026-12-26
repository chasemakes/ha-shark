"""Base class for Shark entities."""

from __future__ import annotations

from homeassistant.const import CONF_MAC
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SharkCoordinator


class SharkEntity(CoordinatorEntity[SharkCoordinator]):
    """An entity that belongs to a vacuum."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SharkCoordinator, key: str) -> None:
        """Link the entity to its vacuum."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        device_id = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{device_id}_{key}"
        mac = entry.data.get(CONF_MAC)
        self._attr_device_info = DeviceInfo(
            connections={(CONNECTION_NETWORK_MAC, mac)} if mac else set(),
            identifiers={(DOMAIN, device_id)},
            manufacturer="Shark",
            model="Robot vacuum",
            name=entry.title,
        )
