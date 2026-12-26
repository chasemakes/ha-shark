"""Messages we send to the vacuum. See docs/PROTOCOL.md for the field numbers."""

from __future__ import annotations

from collections.abc import Sequence

from .wire import bytes_field, int_field, text_field

# Requests for information. These never move the vacuum.
GET_STATUS = bytes_field(8, int_field(1, 3))
GET_SAVED_MAP = int_field(39, 1)

# Commands.
START = int_field(16, 9)  # Also resumes a paused clean.
PAUSE = int_field(16, 8)
DOCK = int_field(16, 17)
LOCATE = int_field(25, 104)


def select_rooms(map_id: str, rooms: Sequence[str]) -> bytes:
    """Choose which rooms the next START cleans.

    This is the short form, which leaves out the room outlines. The Shark app
    also sends those, and an outdated copy can rename or reshape rooms.
    """
    if not rooms:
        raise ValueError("choose at least one room")
    selection = b"".join(text_field(1, room) for room in rooms) + text_field(3, map_id)
    return int_field(16, 11) + int_field(39, 2) + bytes_field(41, selection)
