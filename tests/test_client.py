from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest

from custom_components.shark_local.protocol import (
    START,
    SavedMap,
    SharkClient,
    SharkConnectionError,
    SharkTimeoutError,
    State,
    Status,
    UnknownRoomError,
)
from custom_components.shark_local.protocol.commands import (
    GET_SAVED_MAP,
    GET_STATUS,
    select_rooms,
)

from .fake_vacuum import HOST, MAP_ID, ROOMS, FakeVacuum, status_message


async def test_reading_only_sends_requests(vacuum: FakeVacuum) -> None:
    async with SharkClient(HOST) as client:
        assert await client.get_status() == Status(State.FULLY_CHARGED, 100)
        assert await client.get_map() == SavedMap(MAP_ID, ROOMS)
    assert vacuum.received == [GET_STATUS, GET_SAVED_MAP]
    assert not vacuum.connections


async def test_cleaning_rooms_uses_the_current_map(vacuum: FakeVacuum) -> None:
    async with SharkClient(HOST) as client:
        await client.clean_rooms(["Office", "Kid’s Room"])
    assert vacuum.received == [
        GET_SAVED_MAP,
        select_rooms(MAP_ID, ["Office", "Kid’s Room"]),
        START,
    ]


async def test_a_missing_room_stops_the_clean(vacuum: FakeVacuum) -> None:
    async with SharkClient(HOST) as client:
        with pytest.raises(UnknownRoomError) as err:
            await client.clean_rooms(["Kitchen", "Attic"])
    assert err.value.rooms == ["Attic"]
    assert vacuum.commands == []


async def test_unreachable(vacuum: FakeVacuum) -> None:
    vacuum.online = False
    async with SharkClient(HOST) as client:
        with pytest.raises(SharkConnectionError):
            await client.get_status(timeout=0.05)
        with pytest.raises(SharkConnectionError):
            await client.send(START)


async def test_no_answer(vacuum: FakeVacuum) -> None:
    vacuum.answers = False
    async with SharkClient(HOST) as client:
        with pytest.raises(SharkTimeoutError):
            await client.get_status(timeout=0.05)


async def test_damaged_messages_are_skipped(vacuum: FakeVacuum) -> None:
    seen: list[Status] = []
    async with SharkClient(HOST, on_status=seen.append) as client:
        await client.get_status()
        vacuum.say_raw(b"not base64!")
        vacuum.say(b"\x08\x80")
        vacuum.say(status_message(State.CLEANING, 90))
        await asyncio.sleep(0.01)
        assert await client.get_status() == Status(State.FULLY_CHARGED, 100)
    assert seen[1] == Status(State.CLEANING, 90)


async def test_reconnects(vacuum: FakeVacuum) -> None:
    real_sleep = asyncio.sleep
    with patch(
        "custom_components.shark_local.protocol.client.asyncio.sleep",
        lambda _: real_sleep(0.01),
    ):
        async with SharkClient(HOST) as client:
            await client.get_status()
            vacuum.drop()
            await real_sleep(0.02)
            with pytest.raises(SharkConnectionError):
                await client.get_status(timeout=0.05)
            vacuum.online = True
            assert await client.get_status() == Status(State.FULLY_CHARGED, 100)


async def test_a_dropped_connection_fails_right_away(vacuum: FakeVacuum) -> None:
    vacuum.answers = False
    async with SharkClient(HOST) as client:
        request = asyncio.create_task(client.get_status(timeout=60))
        await asyncio.sleep(0.01)
        vacuum.drop()
        async with asyncio.timeout(1):
            with pytest.raises(SharkConnectionError):
                await request


async def test_stopping_twice_is_fine(vacuum: FakeVacuum) -> None:
    client = SharkClient(HOST)
    await client.stop()
    client.start()
    await client.stop()
    await client.stop()
