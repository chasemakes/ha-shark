"""Messages the vacuum sends. See docs/PROTOCOL.md for the field numbers."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

from . import wire

_MAP_TYPE_SAVED = 4
# The Shark app stores spot cleans as extra rooms with this name.
_SPOT_PREFIX = "PinDrop"


class State(IntEnum):
    """What the vacuum is doing (status field 4)."""

    SLEEPING = 2
    WAITING = 3
    PAUSED = 4
    ERROR = 5
    CLEANING = 6
    RETURNING = 7
    SPOT_CLEANING = 8
    EDGE_CLEANING = 9
    CHARGING = 13
    FULLY_CHARGED = 14
    GOING_TO_TARGET = 15
    ZONE_CLEANING = 16
    EXPLORING = 24
    RETURNING_AGAIN = 25
    RETURNING_FROM_EXPLORING = 26
    LOCATING_ITSELF = 28
    DOCKING_AT_BASE = 29
    MOPPING = 30
    EXPLORING_CARPET = 31


class Locating(IntEnum):
    """How finding itself on the saved map is going (status field 41)."""

    TRYING = 1
    FAILED = 2
    FOUND = 3
    NOT_STARTED = 4


@dataclass(frozen=True, slots=True)
class Status:
    """A status report."""

    state: int
    battery: int | None = None
    errors: tuple[int, ...] = ()
    warnings: tuple[int, ...] = ()
    locating: int | None = None


@dataclass(frozen=True, slots=True)
class SavedMap:
    """The parts of the saved map needed to clean rooms."""

    map_id: str
    rooms: tuple[str, ...]


def parse_status(fields: wire.Fields) -> Status | None:
    """Read a status report, or return None if this message is not one."""
    state = wire.first_int(fields, 4)
    if state is None:
        return None
    battery = None
    if device := wire.first_bytes(fields, 9):
        level = wire.first_int(wire.parse(device), 8)
        if level is not None and 0 <= level <= 100:
            battery = level
    return Status(
        state=state,
        battery=battery,
        errors=tuple(code for code in wire.all_ints(fields, 5) if code),
        warnings=tuple(code for code in wire.all_ints(fields, 6) if code),
        locating=wire.first_int(fields, 41),
    )


def parse_saved_map(fields: wire.Fields) -> SavedMap | None:
    """Read the saved map, or return None for live maps and other messages."""
    blob = wire.first_bytes(fields, 7)
    if blob is None:
        return None
    map_fields = wire.parse(blob)
    is_saved = (
        wire.first_int(map_fields, 4) == _MAP_TYPE_SAVED
        or wire.first_int(fields, 3) == 1
    )
    map_id = wire.first_text(map_fields, 3)
    if not is_saved or not map_id:
        return None
    rooms: list[str] = []
    for record in map_fields.get(15, []):
        if not isinstance(record, bytes):
            continue
        name = wire.first_text(wire.parse(record), 2)
        if name and not name.startswith(_SPOT_PREFIX) and name not in rooms:
            rooms.append(name)
    return SavedMap(map_id=map_id, rooms=tuple(rooms))
