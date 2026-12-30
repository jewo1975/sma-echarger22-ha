"""Shared polling coordinator."""
import logging
from datetime import timedelta

from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import ChargerAuthError, ChargerError

_LOGGER = logging.getLogger(__name__)


class ChargerCoordinator(DataUpdateCoordinator):
    def __init__(self, hass, entry, client, interval):
        super().__init__(
            hass, _LOGGER, config_entry=entry,
            name="SMA eCharger 22",
            update_interval=timedelta(seconds=interval),
            always_update=False,
        )
        self.client = client

    async def _async_update_data(self):
        try:
            return await self.client.async_read()
        except ChargerAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from None
        except ChargerError as err:
            raise UpdateFailed(str(err)) from None
