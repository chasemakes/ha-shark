"""A pretend vacuum. It speaks the real message format with made-up rooms."""

from __future__ import annotations

import asyncio
import base64
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Self

import aiomqtt

from custom_components.shark_local.protocol import commands, wire
from custom_components.shark_local.protocol.messages import State

HOST = "192.0.2.10"
MAC = "f0:b0:40:00:00:01"
MAP_ID = "ABCD1234"
ROOMS = ("Kitchen", "Office", "Kid’s Room")


def status_message(
    state: int = State.FULLY_CHARGED,
    battery: int | None = 100,
    errors: tuple[int, ...] = (),
    locating: int | None = None,
) -> bytes:
    message = wire.int_field(1, 123456) + wire.int_field(4, state)
    message += b"".join(wire.int_field(5, code) for code in errors)
    device = wire.int_field(1, 3)
    if battery is not None:
        device += wire.int_field(8, battery)
    message += wire.bytes_field(9, device)
    if locating is not None:
        message += wire.int_field(41, locating)
    return message


def map_message(
    rooms: tuple[str, ...] = ROOMS, *, saved: bool = True, map_id: str = MAP_ID
) -> bytes:
    content = wire.text_field(2, "unnamed") + wire.text_field(3, map_id)
    content += wire.int_field(4, 4 if saved else 1)
    for room in rooms:
        content += wire.bytes_field(15, wire.text_field(2, room) + wire.int_field(5, 2))
    return wire.bytes_field(7, content)


class FakeVacuum:
    """Keeps the state of the vacuum and records every command."""

    def __init__(self) -> None:
        self.online = True
        self.answers = True
        self.state: int = State.FULLY_CHARGED
        self.battery: int | None = 100
        self.errors: tuple[int, ...] = ()
        self.locating: int | None = None
        self.rooms = ROOMS
        self.received: list[bytes] = []
        self.connections: set[asyncio.Queue[bytes | None]] = set()

    @property
    def commands(self) -> list[bytes]:
        """Everything received except requests for information."""
        requests = (commands.GET_STATUS, commands.GET_SAVED_MAP)
        return [message for message in self.received if message not in requests]

    def say(self, message: bytes) -> None:
        self.say_raw(base64.b64encode(message))

    def say_raw(self, payload: bytes) -> None:
        for queue in self.connections:
            queue.put_nowait(payload)

    def report(self) -> None:
        self.say(status_message(self.state, self.battery, self.errors, self.locating))

    def drop(self) -> None:
        """Go offline."""
        self.online = False
        for queue in self.connections:
            queue.put_nowait(None)

    def hear(self, message: bytes) -> None:
        self.received.append(message)
        if not self.answers:
            return
        if message == commands.GET_SAVED_MAP:
            self.say(map_message(self.rooms))
            return
        if message == commands.START:
            self.state = State.CLEANING
        elif message == commands.PAUSE:
            self.state = State.PAUSED
        elif message == commands.DOCK:
            self.state = State.RETURNING
        self.report()

    def client(self, hostname: str, port: int, **_: object) -> FakeMqtt:
        assert (hostname, port) == (HOST, 1883)
        return FakeMqtt(self)


class FakeMqtt:
    """Stands in for aiomqtt.Client."""

    def __init__(self, vacuum: FakeVacuum) -> None:
        self._vacuum = vacuum
        self._queue: asyncio.Queue[bytes | None] = asyncio.Queue()

    async def __aenter__(self) -> Self:
        if not self._vacuum.online:
            raise aiomqtt.MqttError("offline")
        return self

    async def __aexit__(self, *_: object) -> None:
        self._vacuum.connections.discard(self._queue)

    async def subscribe(self, topic: str) -> None:
        assert topic == "/qfeel/PbOutput"
        self._vacuum.connections.add(self._queue)

    async def publish(self, topic: str, payload: bytes) -> None:
        assert topic == "/qfeel/PbInput"
        if not self._vacuum.online:
            raise aiomqtt.MqttError("offline")
        self._vacuum.hear(base64.b64decode(payload, validate=True))

    @property
    async def messages(self) -> AsyncIterator[SimpleNamespace]:
        while (payload := await self._queue.get()) is not None:
            yield SimpleNamespace(payload=payload)
        raise aiomqtt.MqttError("connection lost")
