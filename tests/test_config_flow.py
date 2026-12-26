from __future__ import annotations

from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_DHCP, SOURCE_USER
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.shark_local.const import DOMAIN

from .fake_vacuum import HOST, MAC, FakeVacuum

FOUND = DhcpServiceInfo(ip=HOST, hostname="shark", macaddress=MAC.replace(":", ""))
FORM = {CONF_HOST: f" {HOST} ", CONF_NAME: "Upstairs Vacuum"}


@pytest.fixture(autouse=True)
def _short_timeout():
    with patch(
        "custom_components.shark_local.protocol.client.SharkClient.get_status.__defaults__",
        (0.05,),
    ):
        yield


async def _start(hass: HomeAssistant, source: str, data=None):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": source}, data=data
    )


async def test_add_by_address(hass: HomeAssistant, vacuum: FakeVacuum) -> None:
    result = await _start(hass, SOURCE_USER)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], FORM)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Upstairs Vacuum"
    assert result["data"] == {CONF_HOST: HOST, CONF_MAC: MAC}
    assert result["result"].unique_id == MAC
    assert vacuum.commands == []


async def test_wrong_address_can_be_corrected(
    hass: HomeAssistant, vacuum: FakeVacuum
) -> None:
    vacuum.online = False
    result = await _start(hass, SOURCE_USER)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], FORM)
    assert result["errors"] == {"base": "cannot_connect"}
    vacuum.online = True
    result = await hass.config_entries.flow.async_configure(result["flow_id"], FORM)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_the_same_vacuum_is_not_added_twice(
    hass: HomeAssistant, ready: MockConfigEntry
) -> None:
    result = await _start(hass, SOURCE_USER)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], FORM)
    assert (result["type"], result["reason"]) == (
        FlowResultType.ABORT,
        "already_configured",
    )


async def test_discovered(hass: HomeAssistant, vacuum: FakeVacuum) -> None:
    result = await _start(hass, SOURCE_DHCP, FOUND)
    assert (result["type"], result["step_id"]) == (FlowResultType.FORM, "confirm")
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_NAME: "Upstairs Vacuum"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_HOST: HOST, CONF_MAC: MAC}


async def test_other_brands_are_ignored(
    hass: HomeAssistant, vacuum: FakeVacuum
) -> None:
    vacuum.online = False
    result = await _start(hass, SOURCE_DHCP, FOUND)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "not_supported")


async def test_a_new_address_is_picked_up(
    hass: HomeAssistant, vacuum: FakeVacuum
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id=MAC, data={CONF_HOST: "192.0.2.99", CONF_MAC: MAC}
    )
    entry.add_to_hass(hass)
    result = await _start(hass, SOURCE_DHCP, FOUND)
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == HOST


async def test_change_address(
    hass: HomeAssistant, entry: MockConfigEntry, vacuum: FakeVacuum
) -> None:
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        entry, data={CONF_HOST: "192.0.2.99", CONF_MAC: MAC}
    )
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: HOST}
    )
    await hass.async_block_till_done()
    assert result["reason"] == "reconfigure_successful"
    assert entry.data[CONF_HOST] == HOST


async def test_change_address_refuses_another_vacuum(
    hass: HomeAssistant, entry: MockConfigEntry, vacuum: FakeVacuum
) -> None:
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    with patch(
        "custom_components.shark_local.config_flow.get_mac_address",
        return_value="f0:b0:40:00:00:02",
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: HOST}
        )
    assert result["reason"] == "different_vacuum"
