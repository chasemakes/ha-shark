from __future__ import annotations

from collections.abc import Generator
from unittest.mock import patch

import pytest
from homeassistant.const import CONF_HOST, CONF_MAC
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shark_local.const import DOMAIN

from .fake_vacuum import HOST, MAC, FakeVacuum


@pytest.fixture(autouse=True)
def _custom_integrations(request: pytest.FixtureRequest) -> None:
    """Let Home Assistant load this integration, in tests that use it."""
    if "hass" in request.fixturenames:
        request.getfixturevalue("enable_custom_integrations")


@pytest.fixture
def vacuum() -> Generator[FakeVacuum]:
    fake = FakeVacuum()
    with (
        patch(
            "custom_components.shark_local.protocol.client.aiomqtt.Client", fake.client
        ),
        patch(
            "custom_components.shark_local.config_flow.get_mac_address",
            return_value=MAC,
        ),
    ):
        yield fake


@pytest.fixture
def entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Upstairs Vacuum",
        unique_id=MAC,
        data={CONF_HOST: HOST, CONF_MAC: MAC},
    )


@pytest.fixture
async def ready(
    hass: HomeAssistant, entry: MockConfigEntry, vacuum: FakeVacuum
) -> MockConfigEntry:
    """A vacuum that is set up and online."""
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=False)
    return entry
