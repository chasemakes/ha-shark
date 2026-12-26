"""Control Shark robot vacuums over the local network."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import SharkConfigEntry, SharkCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.VACUUM]


async def async_setup_entry(hass: HomeAssistant, entry: SharkConfigEntry) -> bool:
    """Connect to a vacuum."""
    coordinator = SharkCoordinator(hass, entry)
    entry.async_on_unload(coordinator.client.stop)
    coordinator.client.start()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # The map is large and only needed for room cleaning, so don't wait for it.
    entry.async_create_background_task(
        hass, coordinator.async_load_map(), f"{entry.title} map"
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SharkConfigEntry) -> bool:
    """Disconnect from a vacuum."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
