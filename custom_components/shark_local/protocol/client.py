"""A connection to one vacuum's built-in MQTT broker."""

from __future__ import annotations

import asyncio
import base64
import binascii
import logging
from collections.abc import Callable, Sequence
from typing import Self

import aiomqtt

from . import commands, wire
from .errors import SharkConnectionError, SharkTimeoutError, UnknownRoomError
from .messages import SavedMap, Status, parse_saved_map, parse_status

_LOGGER = logging.getLogger(__name__)

PORT = 1883
TOPIC_TO_VACUUM = "/qfeel/PbInput"
TOPIC_FROM_VACUUM = "/qfeel/PbOutput"

STATUS_TIMEOUT = 10.0
MAP_TIMEOUT = 20.0  # A saved map is around 400 KB.
MAX_RETRY_DELAY = 60.0


class SharkClient:
    """Stays connected to a vacuum and reconnects when it drops off Wi-Fi."""

    def __init__(
        self,
        host: str,
        *,
        on_status: Callable[[Status], None] | None = None,
        on_map: Callable[[SavedMap], None] | None = None,
    ) -> None:
        """Set up the client. Nothing is sent until start()."""
        self._host = host
        self._on_status = on_status
        self._on_map = on_map
        self._mqtt: aiomqtt.Client | None = None
        self._connected = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self._status_waiters: set[asyncio.Future[Status]] = set()
        self._map_waiters: set[asyncio.Future[SavedMap]] = set()

    def start(self) -> None:
        """Connect in the background."""
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name=f"shark {self._host}")

    async def stop(self) -> None:
        """Disconnect."""
        if (task := self._task) is None:
            return
        self._task = None
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

    async def __aenter__(self) -> Self:
        """Connect for the length of a with block."""
        self.start()
        return self

    async def __aexit__(self, *_: object) -> None:
        """Disconnect."""
        await self.stop()

    async def get_status(self, timeout: float = STATUS_TIMEOUT) -> Status:
        """Ask for a status report."""
        return await self._request(commands.GET_STATUS, self._status_waiters, timeout)

    async def get_map(self, timeout: float = MAP_TIMEOUT) -> SavedMap:
        """Ask for the saved map. This does not move the vacuum."""
        return await self._request(commands.GET_SAVED_MAP, self._map_waiters, timeout)

    async def send(self, message: bytes) -> None:
        """Send a command."""
        if (mqtt := self._mqtt) is None:
            raise SharkConnectionError(f"not connected to {self._host}")
        try:
            await mqtt.publish(TOPIC_TO_VACUUM, base64.b64encode(message))
        except aiomqtt.MqttError as err:
            raise SharkConnectionError(str(err)) from err

    async def clean_rooms(self, rooms: Sequence[str]) -> None:
        """Clean only these rooms, using the names from the Shark app."""
        # Always check against a fresh map: rooms are matched by name, and both
        # the names and the map id change when the map is edited or redone.
        saved = await self.get_map()
        if missing := [room for room in rooms if room not in saved.rooms]:
            raise UnknownRoomError(missing)
        await self.send(commands.select_rooms(saved.map_id, rooms))
        await self.send(commands.START)

    async def _request[T](
        self, message: bytes, waiters: set[asyncio.Future[T]], timeout: float
    ) -> T:
        reply: asyncio.Future[T] = asyncio.get_running_loop().create_future()
        try:
            async with asyncio.timeout(timeout):
                await self._connected.wait()
                waiters.add(reply)
                await self.send(message)
                return await reply
        except TimeoutError as err:
            if not self._connected.is_set():
                raise SharkConnectionError(f"could not reach {self._host}") from err
            raise SharkTimeoutError(f"no answer from {self._host}") from err
        finally:
            waiters.discard(reply)

    async def _run(self) -> None:
        delay = 1.0
        while True:
            try:
                async with aiomqtt.Client(
                    self._host, PORT, timeout=STATUS_TIMEOUT, keepalive=30
                ) as mqtt:
                    await mqtt.subscribe(TOPIC_FROM_VACUUM)
                    self._mqtt = mqtt
                    self._connected.set()
                    delay = 1.0
                    async for message in mqtt.messages:
                        self._handle(message.payload)
            except aiomqtt.MqttError as err:
                _LOGGER.debug("Connection to %s lost: %s", self._host, err)
            finally:
                self._mqtt = None
                self._connected.clear()
                self._fail_waiters()
            await asyncio.sleep(delay)
            delay = min(delay * 2, MAX_RETRY_DELAY)

    def _fail_waiters(self) -> None:
        """Answers can't arrive after a dropped connection, so stop waiting."""
        for waiter in (*self._status_waiters, *self._map_waiters):
            if not waiter.done():
                waiter.set_exception(
                    SharkConnectionError(f"lost connection to {self._host}")
                )

    def _handle(self, payload: object) -> None:
        """Read one message. A damaged message is skipped, never fatal."""
        try:
            if not isinstance(payload, bytes | bytearray):
                raise TypeError(f"unexpected {type(payload).__name__}")
            fields = wire.parse(base64.b64decode(payload, validate=True))
            status = parse_status(fields)
            saved = parse_saved_map(fields)
        except (TypeError, binascii.Error, wire.WireError) as err:
            _LOGGER.debug("Skipped a message from %s: %s", self._host, err)
            return
        if status is not None:
            _resolve(self._status_waiters, status)
            if self._on_status:
                self._on_status(status)
        if saved is not None:
            _resolve(self._map_waiters, saved)
            if self._on_map:
                self._on_map(saved)


def _resolve[T](waiters: set[asyncio.Future[T]], value: T) -> None:
    for waiter in waiters:
        if not waiter.done():
            waiter.set_result(value)
