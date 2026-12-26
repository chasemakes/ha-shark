"""The small part of the protobuf wire format that Shark messages use.

The vacuum's schema is not public, so messages are read by field number.
"""

from __future__ import annotations

_VARINT = 0
_FIXED64 = 1
_BYTES = 2
_FIXED32 = 5
_FIXED_SIZE = {_FIXED64: 8, _FIXED32: 4}

type Fields = dict[int, list[int | bytes]]


class WireError(ValueError):
    """The data is not a complete, valid message."""


def _read_varint(data: bytes, pos: int) -> tuple[int, int]:
    value = shift = 0
    while True:
        if pos >= len(data):
            raise WireError("message ends inside a number")
        byte = data[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, pos
        shift += 7
        if shift > 63:
            raise WireError("number is too long")


def parse(data: bytes) -> Fields:
    """Read one message level. Nested messages are left as bytes."""
    fields: Fields = {}
    pos = 0
    while pos < len(data):
        tag, pos = _read_varint(data, pos)
        number, wire_type = tag >> 3, tag & 0x07
        if number == 0:
            raise WireError("field number 0 is not allowed")
        value: int | bytes
        if wire_type == _VARINT:
            value, pos = _read_varint(data, pos)
        elif wire_type in (_BYTES, _FIXED64, _FIXED32):
            if wire_type == _BYTES:
                size, pos = _read_varint(data, pos)
            else:
                size = _FIXED_SIZE[wire_type]
            value = data[pos : pos + size]
            if len(value) != size:
                raise WireError("message ends inside a field")
            pos += size
        else:
            raise WireError(f"unsupported wire type {wire_type}")
        fields.setdefault(number, []).append(value)
    return fields


def first_int(fields: Fields, number: int) -> int | None:
    """Return the first value of a field if it is a number."""
    value = fields.get(number, [None])[0]
    return value if isinstance(value, int) else None


def first_bytes(fields: Fields, number: int) -> bytes | None:
    """Return the first value of a field if it is bytes, text or a message."""
    value = fields.get(number, [None])[0]
    return value if isinstance(value, bytes) else None


def first_text(fields: Fields, number: int) -> str | None:
    """Return the first value of a field as text."""
    value = first_bytes(fields, number)
    if value is None:
        return None
    try:
        return value.decode()
    except UnicodeDecodeError:
        return None


def all_ints(fields: Fields, number: int) -> tuple[int, ...]:
    """Return a repeated number field, whether or not it is packed."""
    result: list[int] = []
    for value in fields.get(number, []):
        if isinstance(value, int):
            result.append(value)
            continue
        pos = 0
        while pos < len(value):
            item, pos = _read_varint(value, pos)
            result.append(item)
    return tuple(result)


def _varint(value: int) -> bytes:
    if value < 0:
        raise ValueError("negative numbers are not supported")
    out = bytearray()
    while value > 0x7F:
        out.append(value & 0x7F | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def int_field(number: int, value: int) -> bytes:
    """Encode a number field."""
    return _varint(number << 3 | _VARINT) + _varint(value)


def bytes_field(number: int, value: bytes) -> bytes:
    """Encode a bytes field or a nested message."""
    return _varint(number << 3 | _BYTES) + _varint(len(value)) + value


def text_field(number: int, value: str) -> bytes:
    """Encode a text field."""
    return bytes_field(number, value.encode())
