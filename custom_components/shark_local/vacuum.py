"""The vacuum itself."""

from __future__ import annotations

from typing import Any

from homeassistant.components.vacuum import (
    Segment,
    StateVacuumEntity,
    VacuumActivity,
    VacuumEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import SharkConfigEntry, SharkCoordinator
from .entity import SharkEntity
from .protocol import (
    DOCK,
    LOCATE,
    PAUSE,
    START,
    SavedMap,
    SharkError,
    State,
    UnknownRoomError,
)

PARALLEL_UPDATES = 1

ACTIVITIES: dict[int, VacuumActivity] = {
    State.SLEEPING: VacuumActivity.IDLE,
    State.WAITING: VacuumActivity.IDLE,
    State.PAUSED: VacuumActivity.PAUSED,
    State.ERROR: VacuumActivity.ERROR,
    State.CLEANING: VacuumActivity.CLEANING,
    State.SPOT_CLEANING: VacuumActivity.CLEANING,
    State.EDGE_CLEANING: VacuumActivity.CLEANING,
    State.GOING_TO_TARGET: VacuumActivity.CLEANING,
    State.ZONE_CLEANING: VacuumActivity.CLEANING,
    State.EXPLORING: VacuumActivity.CLEANING,
    State.EXPLORING_CARPET: VacuumActivity.CLEANING,
    State.LOCATING_ITSELF: VacuumActivity.CLEANING,
    State.MOPPING: VacuumActivity.CLEANING,
    State.RETURNING: VacuumActivity.RETURNING,
    State.RETURNING_AGAIN: VacuumActivity.RETURNING,
    State.RETURNING_FROM_EXPLORING: VacuumActivity.RETURNING,
    State.DOCKING_AT_BASE: VacuumActivity.RETURNING,
    State.CHARGING: VacuumActivity.DOCKED,
    State.FULLY_CHARGED: VacuumActivity.DOCKED,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SharkConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the vacuum."""
    async_add_entities([SharkVacuum(entry.runtime_data)])


def _segments(saved: SavedMap) -> list[Segment]:
    # The vacuum picks rooms by name, so the name is the only usable id.
    return [Segment(id=room, name=room) for room in saved.rooms]


class SharkVacuum(SharkEntity, StateVacuumEntity):
    """A Shark robot vacuum."""

    _attr_name = None
    # There is no STOP: the vacuum can only pause or return to its dock.
    _attr_supported_features = (
        VacuumEntityFeature.CLEAN_AREA
        | VacuumEntityFeature.LOCATE
        | VacuumEntityFeature.PAUSE
        | VacuumEntityFeature.RETURN_HOME
        | VacuumEntityFeature.START
        | VacuumEntityFeature.STATE
    )

    def __init__(self, coordinator: SharkCoordinator) -> None:
        """Set up the vacuum."""
        super().__init__(coordinator, "vacuum")
        self._checked_map: SavedMap | None = None

    @property
    def activity(self) -> VacuumActivity | None:
        """What the vacuum is doing."""
        return ACTIVITIES.get(self.coordinator.data.state)

    async def async_added_to_hass(self) -> None:
        """Compare the rooms as soon as the entity is ready."""
        await super().async_added_to_hass()
        self._check_rooms()

    @callback
    def _handle_coordinator_update(self) -> None:
        self._check_rooms()
        super()._handle_coordinator_update()

    @callback
    def _check_rooms(self) -> None:
        """Ask the user to match rooms again if they changed in the Shark app."""
        saved = self.coordinator.saved_map
        if saved is None or saved == self._checked_map or self.registry_entry is None:
            return
        self._checked_map = saved
        if (known := self.last_seen_segments) is None:
            return
        if {segment.id for segment in known} != set(saved.rooms):
            self.async_create_segments_issue()

    async def async_start(self) -> None:
        """Start cleaning, or continue a paused clean."""
        await self._send(START)

    async def async_pause(self) -> None:
        """Pause cleaning."""
        await self._send(PAUSE)

    async def async_return_to_base(self, **kwargs: Any) -> None:
        """Return to the dock."""
        await self._send(DOCK)

    async def async_locate(self, **kwargs: Any) -> None:
        """Make a sound to help find the vacuum."""
        await self._send(LOCATE)

    async def async_get_segments(self) -> list[Segment]:
        """Return the rooms on the vacuum's saved map."""
        try:
            return _segments(await self.coordinator.client.get_map())
        except SharkError as err:
            raise _command_failed() from err

    async def async_clean_segments(self, segment_ids: list[str], **kwargs: Any) -> None:
        """Clean specific rooms."""
        try:
            await self.coordinator.client.clean_rooms(segment_ids)
        except UnknownRoomError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unknown_room",
                translation_placeholders={"rooms": ", ".join(err.rooms)},
            ) from err
        except SharkError as err:
            raise _command_failed() from err
        await self.coordinator.async_request_refresh()

    async def _send(self, message: bytes) -> None:
        try:
            await self.coordinator.client.send(message)
        except SharkError as err:
            raise _command_failed() from err
        await self.coordinator.async_request_refresh()


def _command_failed() -> HomeAssistantError:
    return HomeAssistantError(
        translation_domain=DOMAIN, translation_key="command_failed"
    )
