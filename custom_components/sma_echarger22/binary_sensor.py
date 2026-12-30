"""Binary sensors derived from the verified eCharger charge status code."""
from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)

from .calculations import vehicle_charging, vehicle_connected
from .entity import ChargerDerivedEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        ChargerBinarySensor(entry, "vehicle_connected", BinarySensorDeviceClass.PLUG, vehicle_connected),
        ChargerBinarySensor(entry, "vehicle_charging", BinarySensorDeviceClass.BATTERY_CHARGING, vehicle_charging),
    ])


class ChargerBinarySensor(ChargerDerivedEntity, BinarySensorEntity):
    def __init__(self, entry, key, device_class, getter):
        super().__init__(entry, key)
        self._attr_device_class = device_class
        self._getter = getter

    @property
    def is_on(self):
        return self._getter(self.coordinator.data)
