from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.vacuum import DOMAIN as VACUUM
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.shark_local.coordinator import LOST_AFTER, UPDATE_INTERVAL
from custom_components.shark_local.diagnostics import async_get_config_entry_diagnostics
from custom_components.shark_local.problems import describe
from custom_components.shark_local.protocol import (
    DOCK,
    LOCATE,
    PAUSE,
    START,
    Locating,
    State,
)
from custom_components.shark_local.protocol.commands import select_rooms
from custom_components.shark_local.vacuum import ACTIVITIES

from .fake_vacuum import HOST, MAP_ID, ROOMS, FakeVacuum, map_message, status_message

VACUUM_ID = "vacuum.upstairs_vacuum"
BATTERY_ID = "sensor.upstairs_vacuum_battery"
PROBLEM_ID = "sensor.upstairs_vacuum_problem"
CHARGING_ID = "binary_sensor.upstairs_vacuum_charging"


async def _settle(hass: HomeAssistant) -> None:
    """Let messages arrive. Works while the clock is frozen, unlike sleeping."""
    for _ in range(20):
        await asyncio.sleep(0)
    await hass.async_block_till_done()


async def _call(hass: HomeAssistant, service: str, **data: object) -> None:
    await hass.services.async_call(
        VACUUM, service, {"entity_id": VACUUM_ID, **data}, blocking=True
    )


def _match_rooms(hass: HomeAssistant, rooms: dict[str, str]) -> None:
    """Match vacuum rooms to areas, as the user does in the vacuum's settings."""
    er.async_get(hass).async_update_entity_options(
        VACUUM_ID,
        VACUUM,
        {
            "area_mapping": {area: [room] for area, room in rooms.items()},
            "last_seen_segments": [
                {"id": room, "name": room, "group": None} for room in rooms.values()
            ],
        },
    )


async def test_docked(
    hass: HomeAssistant, ready: MockConfigEntry, vacuum: FakeVacuum
) -> None:
    assert hass.states.get(VACUUM_ID).state == "docked"
    assert hass.states.get(BATTERY_ID).state == "100"
    assert hass.states.get(PROBLEM_ID).state == "None"
    assert hass.states.get(CHARGING_ID).state == "off"
    assert vacuum.commands == [], "setting up must not move the vacuum"


async def test_reports_show_up_without_polling(
    hass: HomeAssistant, ready: MockConfigEntry, vacuum: FakeVacuum
) -> None:
    vacuum.say(status_message(State.ERROR, 62, errors=(21, 199)))
    await _settle(hass)
    assert hass.states.get(VACUUM_ID).state == "error"
    assert hass.states.get(BATTERY_ID).state == "62"
    assert hass.states.get(PROBLEM_ID).state == "Both wheels are stuck, Error 199"

    vacuum.say(status_message(State.CHARGING, battery=None))
    await _settle(hass)
    assert hass.states.get(CHARGING_ID).state == "on"
    assert hass.states.get(BATTERY_ID).state == "62", "keeps the last known level"


@pytest.mark.parametrize(
    ("service", "message", "state"),
    [
        ("start", START, "cleaning"),
        ("pause", PAUSE, "paused"),
        ("return_to_base", DOCK, "returning"),
        ("locate", LOCATE, "docked"),
    ],
)
async def test_commands(
    hass: HomeAssistant,
    ready: MockConfigEntry,
    vacuum: FakeVacuum,
    service: str,
    message: bytes,
    state: str,
) -> None:
    await _call(hass, service)
    await _settle(hass)
    assert vacuum.commands == [message]
    assert hass.states.get(VACUUM_ID).state == state


async def test_clean_an_area(
    hass: HomeAssistant, ready: MockConfigEntry, vacuum: FakeVacuum
) -> None:
    areas = ar.async_get(hass)
    office, kids = areas.async_create("Office"), areas.async_create("Kids")
    _match_rooms(hass, {office.id: "Office", kids.id: "Kid’s Room"})
    await _call(hass, "clean_area", cleaning_area_id=[office.id])
    assert vacuum.commands == [select_rooms(MAP_ID, ["Office"]), START]


async def test_a_renamed_room_does_not_start_the_vacuum(
    hass: HomeAssistant, ready: MockConfigEntry, vacuum: FakeVacuum
) -> None:
    area = ar.async_get(hass).async_create("Office")
    _match_rooms(hass, {area.id: "Office"})
    vacuum.rooms = ("Kitchen", "Study")
    with pytest.raises(ServiceValidationError, match="Office"):
        await _call(hass, "clean_area", cleaning_area_id=[area.id])
    assert vacuum.commands == []


async def test_changed_rooms_ask_the_user_to_match_them_again(
    hass: HomeAssistant, ready: MockConfigEntry, vacuum: FakeVacuum
) -> None:
    _match_rooms(hass, {room: room for room in ROOMS})
    issues = ir.async_get(hass).issues

    vacuum.say(map_message(tuple(reversed(ROOMS))))
    await _settle(hass)
    assert not issues, "a different order is not a change"

    vacuum.say(map_message((*ROOMS, "Attic")))
    await _settle(hass)
    assert [domain for domain, _ in issues] == [VACUUM]


async def _wait(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float
) -> None:
    """Let time pass, including the regular check for a new status."""
    freezer.tick(seconds)
    async_fire_time_changed(hass)
    await _settle(hass)


async def test_alert_when_it_cannot_find_itself(
    hass: HomeAssistant,
    ready: MockConfigEntry,
    vacuum: FakeVacuum,
    freezer: FrozenDateTimeFactory,
) -> None:
    vacuum.state, vacuum.locating = State.CLEANING, Locating.TRYING
    vacuum.report()
    await _settle(hass)
    await _wait(hass, freezer, LOST_AFTER.total_seconds() - 40)
    assert hass.states.get(PROBLEM_ID).state == "None", "this can take a moment"

    await _wait(hass, freezer, 60)
    assert hass.states.get(PROBLEM_ID).state == "Can't find its location"

    vacuum.locating = Locating.FOUND
    vacuum.report()
    await _settle(hass)
    assert hass.states.get(PROBLEM_ID).state == "None"


async def test_alert_right_away_when_it_gives_up(
    hass: HomeAssistant, ready: MockConfigEntry, vacuum: FakeVacuum
) -> None:
    vacuum.say(status_message(State.CLEANING, errors=(70,), locating=Locating.FAILED))
    await _settle(hass)
    assert hass.states.get(PROBLEM_ID).state == "Stuck, Can't find its location"


async def test_no_alert_while_making_a_new_map(
    hass: HomeAssistant,
    ready: MockConfigEntry,
    vacuum: FakeVacuum,
    freezer: FrozenDateTimeFactory,
) -> None:
    vacuum.state, vacuum.locating = State.EXPLORING, Locating.TRYING
    vacuum.report()
    await _settle(hass)
    await _wait(hass, freezer, LOST_AFTER.total_seconds() * 2)
    assert hass.states.get(PROBLEM_ID).state == "None"


async def test_offline_and_back(
    hass: HomeAssistant, ready: MockConfigEntry, vacuum: FakeVacuum
) -> None:
    real_sleep = asyncio.sleep
    with (
        patch(
            "custom_components.shark_local.protocol.client.asyncio.sleep",
            lambda _: real_sleep(0.01),
        ),
        patch(
            "custom_components.shark_local.protocol.client.SharkClient.get_status.__defaults__",
            (0.05,),
        ),
    ):
        vacuum.drop()
        await real_sleep(0.02)
        with pytest.raises(HomeAssistantError):
            await _call(hass, "start")
        async_fire_time_changed(hass, dt_util.utcnow() + UPDATE_INTERVAL * 2)
        await real_sleep(0.1)
        await hass.async_block_till_done()
        assert hass.states.get(VACUUM_ID).state == "unavailable"

        vacuum.online = True
        await real_sleep(0.05)
        vacuum.report()
        await _settle(hass)
        assert hass.states.get(VACUUM_ID).state == "docked"


async def test_retries_when_offline_at_startup(
    hass: HomeAssistant, entry: MockConfigEntry, vacuum: FakeVacuum
) -> None:
    vacuum.online = False
    entry.add_to_hass(hass)
    with patch(
        "custom_components.shark_local.protocol.client.SharkClient.get_status.__defaults__",
        (0.05,),
    ):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload_disconnects(
    hass: HomeAssistant, ready: MockConfigEntry, vacuum: FakeVacuum
) -> None:
    assert vacuum.connections
    assert await hass.config_entries.async_unload(ready.entry_id)
    await hass.async_block_till_done()
    assert not vacuum.connections


async def test_diagnostics_are_private(
    hass: HomeAssistant, ready: MockConfigEntry, vacuum: FakeVacuum
) -> None:
    vacuum.say(map_message())
    await _settle(hass)
    report = await async_get_config_entry_diagnostics(hass, ready)
    assert report["saved_map"] == {"rooms": len(ROOMS)}
    for private in (HOST, MAP_ID, *ROOMS):
        assert private not in str(report)


def test_every_known_state_has_an_activity() -> None:
    assert set(ACTIVITIES) == set(State)


def test_problem_text_fits_in_a_state() -> None:
    assert len(describe(range(100, 200))) <= 255
