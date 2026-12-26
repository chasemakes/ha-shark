"""Message format, checked against payloads captured from real vacuums."""

from __future__ import annotations

import base64

import pytest

from custom_components.shark_local.protocol import commands, wire
from custom_components.shark_local.protocol.messages import (
    SavedMap,
    State,
    Status,
    parse_saved_map,
    parse_status,
)

from .fake_vacuum import MAP_ID, ROOMS, map_message, status_message


@pytest.mark.parametrize(
    ("message", "captured"),
    [
        (commands.GET_STATUS, "QgIIAw=="),
        (commands.GET_SAVED_MAP, "uAIB"),
        (commands.START, "gAEJ"),
        (commands.PAUSE, "gAEI"),
        (commands.DOCK, "gAER"),
        (commands.LOCATE, "yAFo"),
        (
            commands.select_rooms("ABCD1234", ["Kitchen"]),
            "gAELuAICygITCgdLaXRjaGVuGghBQkNEMTIzNA==",
        ),
        (
            commands.select_rooms("ABCD1234", ["Kitchen", "Office"]),
            "gAELuAICygIbCgdLaXRjaGVuCgZPZmZpY2UaCEFCQ0QxMjM0",
        ),
    ],
)
def test_commands_match_captures(message: bytes, captured: str) -> None:
    assert base64.b64encode(message).decode() == captured


def test_select_rooms_needs_a_room() -> None:
    with pytest.raises(ValueError, match="at least one room"):
        commands.select_rooms(MAP_ID, [])


def test_status() -> None:
    fields = wire.parse(status_message(State.ERROR, 41, errors=(21, 70)))
    assert parse_status(fields) == Status(State.ERROR, 41, errors=(21, 70))


def test_status_reads_packed_errors_and_ignores_zero() -> None:
    message = wire.int_field(4, 5) + wire.bytes_field(5, bytes([0, 21, 0xAC, 0x02]))
    assert parse_status(wire.parse(message)) == Status(5, errors=(21, 300))


def test_status_ignores_an_impossible_battery_level() -> None:
    status = parse_status(wire.parse(status_message(battery=250)))
    assert status is not None
    assert status.battery is None


def test_message_without_a_state_is_not_a_status() -> None:
    assert parse_status(wire.parse(wire.int_field(1, 5))) is None


def test_saved_map_leaves_out_spot_cleans() -> None:
    fields = wire.parse(map_message((*ROOMS, "PinDrop0")))
    assert parse_saved_map(fields) == SavedMap(MAP_ID, ROOMS)


def test_live_map_is_not_a_saved_map() -> None:
    assert parse_saved_map(wire.parse(map_message(saved=False))) is None


def test_map_sent_when_docking_is_saved() -> None:
    message = wire.int_field(3, 1) + map_message(saved=False)
    assert parse_saved_map(wire.parse(message)) == SavedMap(MAP_ID, ROOMS)


@pytest.mark.parametrize(
    "data",
    [
        b"\x08",  # Ends after a tag.
        b"\x08\x80",  # Ends inside a number.
        b"\x0a\x05ab",  # Ends inside a field.
        b"\x0d\x01\x02",  # Ends inside a fixed-size field.
        b"\x0b",  # Unsupported wire type.
        b"\x00\x01",  # Field number 0.
        b"\x08" + b"\xff" * 11,  # Number that never ends.
    ],
)
def test_damaged_messages_are_rejected(data: bytes) -> None:
    with pytest.raises(wire.WireError):
        wire.parse(data)


def test_fixed_size_fields_are_skipped_over() -> None:
    data = b"\x0d\x00\x00\x80\x3f" + b"\x11" + b"\x00" * 8 + wire.int_field(4, 14)
    assert wire.first_int(wire.parse(data), 4) == 14
