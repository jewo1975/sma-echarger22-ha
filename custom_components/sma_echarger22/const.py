"""Constants."""
DOMAIN = "sma_echarger22"
CONF_FINGERPRINT = "fingerprint"
CONF_INTERVAL = "interval"
DEFAULT_INTERVAL = 10


def validate_interval(value):
    """Never allow unexpected high-frequency polling."""
    if type(value) is not int or not 10 <= value <= 300:
        raise ValueError("Invalid polling interval")
    return value
