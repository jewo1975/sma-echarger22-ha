"""Sensors for confirmed channels in the live API."""
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.const import EntityCategory, CONF_HOST

from .const import DOMAIN
from .api import GRID_KEYS, GRID_POWER, grid_import, grid_export
from .calculations import (
    CHARGING_OPTIONS, HEALTH_OPTIONS, charging_status, charging_current,
    active_phases, power_factor, health_status, charging_phase_power,
)
from .entity import ChargerDerivedEntity

# key, channel, device class, unit, state class, conversion, diagnostic
M = SensorStateClass.MEASUREMENT
C = SensorDeviceClass
SENSORS = [
    ("charge_power", "Measurement.Metering.GridMs.TotWIn.ChaSta", C.POWER, "W", M, 1, False),
    ("energy_total", "Measurement.Metering.GridMs.TotWhIn.ChaSta", C.ENERGY, "kWh", SensorStateClass.TOTAL_INCREASING, .001, False),
    ("session_energy", "Measurement.ChaSess.WhIn", C.ENERGY, "kWh", None, .001, False),
    ("apparent_power", "Measurement.GridMs.TotVA", C.APPARENT_POWER, "VA", M, 1, False),
    ("reactive_power", "Measurement.GridMs.TotVAr", C.REACTIVE_POWER, "var", M, 1, False),
    ("charging_state_code", "Measurement.Operation.EVeh.ChaStt", None, None, None, 1, False),
    ("vehicle_health_code", "Measurement.Operation.EVeh.Health", None, None, None, 1, True),
    ("device_health_code", "Measurement.Operation.Health", None, None, None, 1, True),
    ("event_code", "Measurement.Operation.Evt.EvtNo", None, None, None, 1, True),
    ("web_connection_code", "Measurement.WebConn.Stt", None, None, None, 1, True),
]
for phase, letter in enumerate("ABC", start=1):
    for key, quantity, cls, unit in (
        ("current", "A", C.CURRENT, "A"),
        ("voltage", "PhV", C.VOLTAGE, "V"),
        ("power", "W", C.POWER, "W"),
        ("apparent_power", "VA", C.APPARENT_POWER, "VA"),
        ("reactive_power", "VAr", C.REACTIVE_POWER, "var"),
    ):
        SENSORS.append((f"{key}_l{phase}", f"Measurement.GridMs.{quantity}.phs{letter}", cls, unit, M, 1, key in ("current", "power")))


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(
        [ChargerSensor(entry, spec) for spec in SENSORS]
        + [ChargerCalculatedSensor(entry, *spec) for spec in calculated_specs()]
        + [GridSensor(entry, *spec) for spec in grid_specs()]
    )


class ChargerSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, entry, spec):
        super().__init__(entry.runtime_data)
        key, self._channel, cls, unit, state, self._factor, diagnostic = spec
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_class = cls
        self._attr_native_unit_of_measurement = unit
        self._attr_state_class = state
        if diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        host = entry.data[CONF_HOST]
        url_host = f"[{host}]" if ":" in host else host
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="SMA eCharger 22",
            manufacturer="SMA",
            model="EVC22-3AC-20",
            configuration_url=f"https://{url_host}",
        )
        if unit is not None:
            self._attr_suggested_display_precision = 3 if unit in ("A", "kWh") else 1

    @property
    def native_value(self):
        value = self.coordinator.data.get(self._channel)
        if value is None:
            return None
        return value if self._factor == 1 else round(value * self._factor, 6)


def calculated_specs():
    """Additional sensors; raw IDs and measurement semantics remain stable."""
    specs = [
        ("charging_status", charging_status, C.ENUM, None, None, CHARGING_OPTIONS, False, None),
        ("active_phases", active_phases, None, None, M, None, False, 0),
        ("power_factor", power_factor, C.POWER_FACTOR, None, M, None, False, 3),
    ]
    for phase in range(3):
        specs.append((
            f"charging_current_l{phase + 1}",
            lambda data, phase=phase: charging_current(data, phase),
            C.CURRENT, "A", M, None, False, 3,
        ))
        specs.append((
            f"charging_power_l{phase + 1}",
            lambda data, phase=phase: charging_phase_power(data, phase),
            C.POWER, "W", M, None, False, 1,
        ))
    for key, channel in (
        ("vehicle_health", "Measurement.Operation.EVeh.Health"),
        ("device_health", "Measurement.Operation.Health"),
        ("web_connection", "Measurement.WebConn.Stt"),
    ):
        specs.append((
            key, lambda data, channel=channel: health_status(data, channel),
            C.ENUM, None, None, HEALTH_OPTIONS, True, None,
        ))
    return specs


class ChargerCalculatedSensor(ChargerDerivedEntity, SensorEntity):
    def __init__(self, entry, key, getter, cls, unit, state, options, diagnostic, precision):
        super().__init__(entry, key)
        self._getter = getter
        self._attr_device_class = cls
        self._attr_native_unit_of_measurement = unit
        self._attr_state_class = state
        if options is not None:
            self._attr_options = list(options)
        if diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if precision is not None:
            self._attr_suggested_display_precision = precision
        if key == "active_phases":
            self._attr_icon = "mdi:sine-wave"

    @property
    def native_value(self):
        return self._getter(self.coordinator.data)


def grid_specs():
    """Nine plant-level values; never confuse them with charger readings."""
    return [
        ("grid_power", lambda data: data.get(GRID_POWER), C.POWER, "W", 1),
        ("grid_import", grid_import, C.POWER, "W", 1),
        ("grid_export", grid_export, C.POWER, "W", 1),
        ("grid_reactive_power", lambda data: data.get("GridConnection.reactive_power"), C.REACTIVE_POWER, "var", 1),
        ("grid_frequency", lambda data: data.get("GridConnection.frequency"), C.FREQUENCY, "Hz", 3),
        ("grid_displacement_factor", lambda data: data.get("GridConnection.displacement_factor"), None, None, 3),
        *[
            (f"grid_voltage_l{phase}", lambda data, phase=phase: data.get(f"GridConnection.voltage_l{phase}"), C.VOLTAGE, "V", 3)
            for phase in range(1, 4)
        ],
    ]


class GridSensor(ChargerDerivedEntity, SensorEntity):
    """Plant meter data supplied by the wallbox, grouped under a separate device."""

    def __init__(self, entry, key, getter, cls, unit, precision):
        super().__init__(entry, key)
        self._getter = getter
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry.entry_id}_grid")},
            name="SMA Netzanschlusspunkt",
            manufacturer="SMA",
            via_device=(DOMAIN, entry.entry_id),
        )
        self._attr_device_class = cls
        self._attr_native_unit_of_measurement = unit
        self._attr_state_class = M
        self._attr_suggested_display_precision = precision
        self._attr_icon = {
            "grid_power": "mdi:flash",
            "grid_reactive_power": "mdi:flash-outline",
            "grid_import": "mdi:transmission-tower-import",
            "grid_export": "mdi:transmission-tower-export",
            "grid_frequency": "mdi:sine-wave",
            "grid_displacement_factor": "mdi:angle-acute",
        }.get(key, "mdi:current-ac")

    @property
    def available(self):
        return super().available and bool(GRID_KEYS.intersection(self.coordinator.data or {}))

    @property
    def native_value(self):
        return self._getter(self.coordinator.data or {})
