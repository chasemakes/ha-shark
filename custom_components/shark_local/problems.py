"""Plain descriptions of the vacuum's error codes.

Only problems a person can do something about are listed. Any other code is
shown by number, so it can still be looked up.
"""

from __future__ import annotations

from collections.abc import Iterable

_PROBLEMS = {
    16: "Left wheel is off the floor",
    17: "Right wheel is off the floor",
    18: "Both wheels are off the floor",
    19: "Left wheel is stuck",
    20: "Right wheel is stuck",
    21: "Both wheels are stuck",
    22: "Suction fan is stuck",
    24: "Left side brush is stuck",
    25: "Right side brush is stuck",
    26: "Both side brushes are stuck",
    27: "Main brush is stuck",
    40: "Battery problem",
    41: "Battery is critically low",
    42: "Battery is too low to start",
    44: "Too hot",
    45: "Too cold",
    46: "Dustbin is missing",
    48: "Could not dock",
    49: "Could not find the dock",
    51: "Could not finish cleaning",
    61: "Started too close to a ledge",
    62: "Started with a wheel off the floor",
    63: "Bumper is stuck",
    65: "Could not free itself",
    66: "Could not reach the room",
    70: "Stuck",
    71: "Blocked by a boundary",
    86: "Could not work out where it is",
    90: "Picked up while cleaning",
    91: "Too dark to navigate",
}

LOST = "Can't find its location"
NO_PROBLEM = "None"
_MAX_STATE_LENGTH = 255


def describe(codes: Iterable[int], *, lost: bool = False) -> str:
    """Turn problems into one line of text."""
    problems = [_PROBLEMS.get(code, f"Error {code}") for code in codes]
    if lost:
        problems.append(LOST)
    text = ", ".join(problems)
    return text[:_MAX_STATE_LENGTH] or NO_PROBLEM
