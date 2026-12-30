"""Pure functions for observed charging states and derived measurements.

The mappings 200111–200113 were confirmed on an EVC22-3AC-20.
Unknown states must not be interpreted as disconnected or not charging.
"""
from __future__ import annotations

import math

CHARGING_STATE = "Measurement.Operation.EVeh.ChaStt"
CHARGE_POWER = "Measurement.Metering.GridMs.TotWIn.ChaSta"
APPARENT_POWER = "Measurement.GridMs.TotVA"
CURRENT_CHANNELS = tuple(
    f"Measurement.GridMs.A.phs{letter}" for letter in "ABC"
)
PHASE_POWER_CHANNELS = tuple(
    f"Measurement.GridMs.W.phs{letter}" for letter in "ABC"
)
PHASE_THRESHOLD_A = 1.0

CHARGING_STATES = {
    200111: "disconnected",
    200112: "connected_idle",
    200113: "charging",
}
CHARGING_OPTIONS = [*CHARGING_STATES.values(), "unknown_code"]

# General SMA health tags; 307 is verified on the live eCharger.
HEALTH_STATES = {307: "ok", 455: "warning", 35: "error"}
HEALTH_OPTIONS = [*HEALTH_STATES.values(), "unknown_code"]


def number(data, channel):
    """Return a finite numeric reading or None, never a fabricated zero."""
    value = data.get(channel)
    if type(value) not in (float, int):
        return None
    try:
        return value if math.isfinite(value) else None
    except OverflowError:
        return None


def charging_status(data):
    code = number(data, CHARGING_STATE)
    return None if code is None else CHARGING_STATES.get(code, "unknown_code")


def vehicle_connected(data):
    state = charging_status(data)
    if state == "disconnected":
        return False
    if state in ("connected_idle", "charging"):
        return True
    return None


def vehicle_charging(data):
    state = charging_status(data)
    if state == "charging":
        return True
    if state in ("disconnected", "connected_idle"):
        return False
    return None


def charging_current(data, phase):
    """Nonnegative magnitude of current during a confirmed charge."""
    current = number(data, CURRENT_CHANNELS[phase])
    charging = vehicle_charging(data)
    if current is None or charging is None:
        return None
    if not charging:
        return 0.0
    return abs(current)


def charging_phase_power(data, phase):
    """Nonnegative charging power; keep signed raw power separately."""
    power = number(data, PHASE_POWER_CHANNELS[phase])
    charging = vehicle_charging(data)
    if power is None or charging is None:
        return None
    if not charging:
        return 0.0
    return max(0.0, power)


def active_phases(data):
    """Count phases with at least 1 A during charging, excluding standby noise."""
    charging = vehicle_charging(data)
    if charging is None:
        return None
    if not charging:
        return 0
    currents = [charging_current(data, phase) for phase in range(3)]
    if any(current is None for current in currents):
        return None
    return sum(current >= PHASE_THRESHOLD_A for current in currents)


def power_factor(data):
    """Total charging active power / apparent power; undefined when not charging."""
    if vehicle_charging(data) is not True:
        return None
    power = number(data, CHARGE_POWER)
    apparent = number(data, APPARENT_POWER)
    if power is None or apparent is None or power < 0 or apparent <= 0:
        return None
    ratio = power / apparent
    # Tolerate small readout/rounding deviations but not inconsistent measurements.
    if ratio > 1.02:
        return None
    return min(ratio, 1.0)


def health_status(data, channel):
    code = number(data, channel)
    return None if code is None else HEALTH_STATES.get(code, "unknown_code")
