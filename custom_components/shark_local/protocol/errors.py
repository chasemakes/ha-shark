"""Errors raised while talking to a vacuum."""

from __future__ import annotations


class SharkError(Exception):
    """Base class for every error in this package."""


class SharkConnectionError(SharkError):
    """The vacuum could not be reached."""


class SharkTimeoutError(SharkError):
    """The vacuum is connected but did not answer in time."""


class UnknownRoomError(SharkError):
    """A room is not on the vacuum's current saved map."""

    def __init__(self, rooms: list[str]) -> None:
        """Remember which rooms were missing."""
        super().__init__(f"not on the saved map: {', '.join(rooms)}")
        self.rooms = rooms
