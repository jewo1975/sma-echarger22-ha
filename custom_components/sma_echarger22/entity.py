"""Shared identity for additional read-only entities."""
from homeassistant.const import CONF_HOST
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


class ChargerDerivedEntity(CoordinatorEntity):
    """Use the existing coordinator and device; never start a second poll."""

    _attr_has_entity_name = True

    def __init__(self, entry, key):
        super().__init__(entry.runtime_data)
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        host = entry.data[CONF_HOST]
        url_host = f"[{host}]" if ":" in host else host
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="SMA eCharger 22",
            manufacturer="SMA",
            model="EVC22-3AC-20",
            configuration_url=f"https://{url_host}",
        )
