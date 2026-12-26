"""Information for bug reports. Leaves out addresses, room names and maps."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import SharkConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SharkConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a vacuum."""
    coordinator = entry.runtime_data
    saved = coordinator.saved_map
    return {
        "connected": coordinator.last_update_success,
        "status": asdict(coordinator.data),
        "saved_map": {"rooms": len(saved.rooms)} if saved else None,
    }
