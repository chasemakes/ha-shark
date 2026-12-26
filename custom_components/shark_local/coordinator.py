"""Keeps one vacuum's status up to date."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN, LOGGER
from .protocol import Locating, SavedMap, SharkClient, SharkError, State, Status

type SharkConfigEntry = ConfigEntry[SharkCoordinator]

# The vacuum also reports changes on its own. Asking regularly fills any gaps
# and notices when it has dropped off the network.
UPDATE_INTERVAL = timedelta(seconds=30)

# Finding itself normally takes about 20 seconds.
LOST_AFTER = timedelta(minutes=2)
# While making a new map there is nothing to find itself on.
_MAPPING = (State.EXPLORING, State.EXPLORING_CARPET)


class SharkCoordinator(DataUpdateCoordinator[Status]):
    """Shares one connection between all of a vacuum's entities."""

    config_entry: SharkConfigEntry

    def __init__(self, hass: HomeAssistant, entry: SharkConfigEntry) -> None:
        """Set up the coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=UPDATE_INTERVAL,
        )
        self.saved_map: SavedMap | None = None
        self._locating_since: datetime | None = None
        self.client = SharkClient(
            entry.data[CONF_HOST], on_status=self._on_status, on_map=self._on_map
        )

    async def _async_update_data(self) -> Status:
        try:
            return self._accept(await self.client.get_status())
        except SharkError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from err

    async def async_load_map(self) -> None:
        """Fetch the saved map. Failing is fine: it is fetched again when needed."""
        try:
            await self.client.get_map()
        except SharkError as err:
            LOGGER.debug("Could not load the saved map of %s: %s", self.name, err)

    @property
    def is_lost(self) -> bool:
        """Whether the vacuum can't tell where it is, such as on the wrong floor."""
        if self.data.locating == Locating.FAILED:
            return True
        since = self._locating_since
        return since is not None and dt_util.utcnow() - since >= LOST_AFTER

    def _accept(self, status: Status) -> Status:
        """Track how long finding itself takes, and fill gaps in the report."""
        if status.locating != Locating.TRYING or status.state in _MAPPING:
            self._locating_since = None
        elif self._locating_since is None:
            self._locating_since = dt_util.utcnow()
        if status.battery is None and self.data is not None:
            return replace(status, battery=self.data.battery)
        return status

    @callback
    def _on_status(self, status: Status) -> None:
        status = self._accept(status)
        if status != self.data or not self.last_update_success:
            self.async_set_updated_data(status)

    @callback
    def _on_map(self, saved: SavedMap) -> None:
        if saved != self.saved_map:
            self.saved_map = saved
            self.async_update_listeners()
