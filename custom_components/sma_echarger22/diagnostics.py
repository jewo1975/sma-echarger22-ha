"""Minimal diagnostic data without account data or tokens."""
from .api import CHANNEL_LIMITS, GRID_KEYS


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = entry.runtime_data
    channels = sorted(set(coordinator.data or {}) & (CHANNEL_LIMITS.keys() | GRID_KEYS))
    return {
        "last_update_success": coordinator.last_update_success,
        "grid_data_available": bool(GRID_KEYS.intersection(channels)),
        "measurement_channel_count": len(channels),
        "measurement_channels": channels,
    }
