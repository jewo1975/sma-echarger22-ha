"""SMA eCharger 22 local read-only integration."""
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import ChargerClient
from .const import CONF_FINGERPRINT, CONF_INTERVAL, DEFAULT_INTERVAL, validate_interval
from .coordinator import ChargerCoordinator

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]


async def async_setup_entry(hass, entry):
    data = entry.data
    client = ChargerClient(
        async_get_clientsession(hass), data[CONF_HOST],
        data[CONF_USERNAME], data[CONF_PASSWORD], data.get(CONF_FINGERPRINT, ""),
    )
    try:
        interval = validate_interval(data.get(CONF_INTERVAL, DEFAULT_INTERVAL))
    except ValueError:
        interval = DEFAULT_INTERVAL
    coordinator = ChargerCoordinator(hass, entry, client, interval)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
