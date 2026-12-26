"""Local protocol for Shark robot vacuums. No Home Assistant imports here."""

from .client import SharkClient
from .commands import DOCK, LOCATE, PAUSE, START
from .errors import (
    SharkConnectionError,
    SharkError,
    SharkTimeoutError,
    UnknownRoomError,
)
from .messages import Locating, SavedMap, State, Status

__all__ = [
    "DOCK",
    "LOCATE",
    "PAUSE",
    "START",
    "Locating",
    "SavedMap",
    "SharkClient",
    "SharkConnectionError",
    "SharkError",
    "SharkTimeoutError",
    "State",
    "Status",
    "UnknownRoomError",
]
