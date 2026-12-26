"""Add a vacuum, either discovered or by its address."""

from __future__ import annotations

from functools import partial
from typing import Any

import voluptuous as vol
from getmac import get_mac_address
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_NAME
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

from .const import DOMAIN
from .protocol import SharkClient, SharkError

DEFAULT_NAME = "Shark vacuum"


async def _is_vacuum(host: str) -> bool:
    """Check that a supported vacuum answers at this address."""
    try:
        async with SharkClient(host) as client:
            await client.get_status()
    except SharkError:
        return False
    return True


class SharkConfigFlow(ConfigFlow, domain=DOMAIN):
    """Set up a vacuum."""

    VERSION = 1

    def __init__(self) -> None:
        """Set up the flow."""
        self._host = ""
        self._mac: str | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a vacuum by address."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            self._async_abort_entries_match({CONF_HOST: host})
            if await _is_vacuum(host):
                await self._async_identify(host)
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                return self._async_create(host, user_input[CONF_NAME])
            errors["base"] = "cannot_connect"
        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_NAME, default=DEFAULT_NAME): str,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(schema, user_input),
            errors=errors,
        )

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        """Handle a device found on the network, or a vacuum that moved address."""
        self._host = discovery_info.ip
        self._mac = format_mac(discovery_info.macaddress)
        await self.async_set_unique_id(self._mac)
        self._abort_if_unique_id_configured(updates={CONF_HOST: self._host})
        self._async_abort_entries_match({CONF_HOST: self._host})
        # Other brands use the same Wi-Fi chip, so make sure it is a vacuum.
        if not await _is_vacuum(self._host):
            return self.async_abort(reason="not_supported")
        self.context["title_placeholders"] = {"name": f"{DEFAULT_NAME} ({self._host})"}
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Name a discovered vacuum."""
        if user_input is not None:
            return self._async_create(self._host, user_input[CONF_NAME])
        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema(
                {vol.Required(CONF_NAME, default=DEFAULT_NAME): str}
            ),
            description_placeholders={"host": self._host},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change a vacuum's address."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            if await _is_vacuum(host):
                await self._async_identify(host)
                if self.unique_id and entry.unique_id:
                    self._abort_if_unique_id_mismatch(reason="different_vacuum")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_HOST: host}
                )
            errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {vol.Required(CONF_HOST, default=entry.data[CONF_HOST]): str}
            ),
            errors=errors,
        )

    async def _async_identify(self, host: str) -> None:
        """Use the network address as the id, since the vacuum has no other."""
        mac = await self.hass.async_add_executor_job(partial(get_mac_address, ip=host))
        if mac and (mac := format_mac(mac)) != "00:00:00:00:00:00":
            self._mac = mac
            await self.async_set_unique_id(mac, raise_on_progress=False)

    def _async_create(self, host: str, name: str) -> ConfigFlowResult:
        data = {CONF_HOST: host}
        if self._mac:
            data[CONF_MAC] = self._mac
        return self.async_create_entry(title=name.strip() or DEFAULT_NAME, data=data)
