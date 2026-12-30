"""Read-only local eCharger client. Only the three confirmed endpoints are used."""
from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import time

import aiohttp


# Only channels used by our entities are retained. Broad limits protect
# against malformed responses without altering valid signed SMA readings.
CHANNEL_LIMITS = {
    "Measurement.Metering.GridMs.TotWIn.ChaSta": (0, 30000),
    "Measurement.Metering.GridMs.TotWhIn.ChaSta": (0, 10**11),
    "Measurement.ChaSess.WhIn": (0, 10**7),
    "Measurement.GridMs.TotVA": (0, 50000),
    "Measurement.GridMs.TotVAr": (-50000, 50000),
}
CODE_CHANNELS = frozenset({
    "Measurement.Operation.EVeh.ChaStt",
    "Measurement.Operation.EVeh.Health",
    "Measurement.Operation.Health",
    "Measurement.Operation.Evt.EvtNo",
    "Measurement.WebConn.Stt",
})
CHANNEL_LIMITS.update({channel: (0, 2**32-1) for channel in CODE_CHANNELS})
for phase in "ABC":
    for quantity, bounds in {
        "A": (-64, 64), "PhV": (0, 400), "W": (-15000, 15000),
        "VA": (0, 20000), "VAr": (-20000, 20000),
    }.items():
        CHANNEL_LIMITS[f"Measurement.GridMs.{quantity}.phs{phase}"] = bounds

GRID_PATH = "/api/v1/widgets/gridconnection"
# Identifiers and units observed in the Plant:1 dashboard response.
# group label, measurement label: (internal key, unit label, lower, upper)
GRID_FIELDS = {
    (2113, 3049): ("GridConnection.active_power", 18, -1000000, 1000000),
    (2113, 3050): ("GridConnection.reactive_power", 16, -1000000, 1000000),
    (2113, 254): ("GridConnection.frequency", 7, 0, 100),
    (2113, 1401): ("GridConnection.displacement_factor", 302, -1, 1),
    (40333, 325): ("GridConnection.voltage_l1", 14, 0, 400),
    (40333, 327): ("GridConnection.voltage_l2", 14, 0, 400),
    (40333, 329): ("GridConnection.voltage_l3", 14, 0, 400),
}
GRID_KEYS = frozenset(field[0] for field in GRID_FIELDS.values())
GRID_POWER = "GridConnection.active_power"

RESPONSE_LIMITS = {
    "/api/v1/token": 64 * 1024,
    "/api/v1/measurements/live/": 512 * 1024,
    GRID_PATH: 64 * 1024,
}
MAX_TOKEN_LENGTH = 4096


class ChargerError(Exception):
    """Sanitized communication error."""


class ChargerAuthError(ChargerError):
    """Cannot authenticate or read measurements with this account."""


class ChargerCertificateError(ChargerError):
    """The selected TLS verification failed."""


def normalize_host(host: str) -> str:
    """Accept only a single IP address or DNS hostname, never a URL."""
    if not isinstance(host, str):
        raise ValueError("Invalid host")
    host = host.strip().lower()
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
        if ":" not in host:
            raise ValueError("Invalid host")
    # Scoped IPv6 addresses are not supported: URL and socket parsers can
    # interpret special characters in zone identifiers differently.
    if not host or "%" in host:
        raise ValueError("Invalid host")
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        labels = host.split(".")
        if len(host) > 253 or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
            for label in labels
        ):
            raise ValueError("Invalid host") from None
        # Reject ambiguous legacy numeric address notation.
        if all(re.fullmatch(r"(?:[0-9]+|0x[0-9a-f]+)", label) for label in labels):
            raise ValueError("Invalid host") from None
        return host
    if addr.version == 6:
        return f"[{addr.compressed}]"
    return str(addr)


def normalize_fingerprint(value: str) -> str:
    if not isinstance(value, str) or len(value) > 256:
        raise ValueError("Invalid SHA-256 fingerprint")
    fingerprint = re.sub(r"[:\s]", "", value).lower()
    if fingerprint and not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
        raise ValueError("Invalid SHA-256 fingerprint")
    return fingerprint


def validate_credentials(username, password):
    """Bound form inputs and reject malformed or empty credentials."""
    if (not isinstance(username, str) or not username.strip() or len(username) > 256
            or not isinstance(password, str) or not password or len(password) > 1024):
        raise ValueError("Invalid credentials")
    try:
        username.encode("utf-8")
        password.encode("utf-8")
    except UnicodeError:
        raise ValueError("Invalid credentials") from None


def valid_token(token):
    return (isinstance(token, str) and 1 <= len(token) <= MAX_TOKEN_LENGTH
            and re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", token) is not None)


def unique_json_object(pairs):
    """Reject ambiguous objects with repeated keys, without echoing their contents."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def parse_measurements(payload: object) -> dict[str, int | float]:
    """Get numeric values, never convert missing values to zero."""
    if not isinstance(payload, list):
        raise ChargerError("Unexpected measurement response")
    result = {}
    seen = set()
    for item in payload:
        if not isinstance(item, dict):
            continue
        key = item.get("channelId")
        values = item.get("values")
        if not isinstance(key, str) or key not in CHANNEL_LIMITS:
            continue
        if key in seen:
            result.pop(key, None)
            continue
        seen.add(key)
        if not isinstance(values, list) or not values:
            continue
        item_value = values[0]
        if not isinstance(item_value, dict):
            continue
        value = item_value.get("value")
        if type(value) not in (int, float):
            continue
        low, high = CHANNEL_LIMITS[key]
        # Compare integers directly first; converting a huge int to float can overflow.
        if not low <= value <= high:
            continue
        if key in CODE_CHANNELS and int(value) != value:
            continue
        result[key] = value
    if not result:
        raise ChargerError("No numeric measurements received")
    return result


def parse_gridconnection(payload: object) -> dict[str, int | float]:
    """Parse only known group/label/unit tuples; omit unrecognized readings."""
    if not isinstance(payload, list):
        return {}
    result = {}
    seen = set()
    for group in payload:
        if not isinstance(group, dict):
            continue
        group_id = group.get("labelTagId")
        entries = group.get("keyValues")
        if type(group_id) is not int or not isinstance(entries, list):
            continue
        for item in entries:
            if not isinstance(item, dict):
                continue
            label = item.get("labelTagId")
            if type(label) is not int:
                continue
            spec = GRID_FIELDS.get((group_id, label))
            if spec is None:
                continue
            key, unit, low, high = spec
            # Conflicting duplicate labels cannot be trusted; don't pick either.
            if key in seen:
                result.pop(key, None)
                continue
            seen.add(key)
            reading = item.get("value")
            if not isinstance(reading, dict):
                continue
            if type(reading.get("unitTagId")) is not int or reading["unitTagId"] != unit:
                continue
            value = reading.get("value")
            if type(value) not in (int, float) or not low <= value <= high:
                continue
            result[key] = value
    return result


def grid_import(data):
    power = data.get(GRID_POWER)
    return None if power is None else max(0, -power)


def grid_export(data):
    power = data.get(GRID_POWER)
    return None if power is None else max(0, power)


class ChargerClient:
    """Credentials and tokens stay in memory; no secrets are logged."""

    def __init__(self, session, host, username, password, fingerprint=""):
        validate_credentials(username, password)
        self._session = session
        self._base = f"https://{normalize_host(host)}"
        self._username = username
        self._password = password
        digest = normalize_fingerprint(fingerprint)
        self._ssl = aiohttp.Fingerprint(bytes.fromhex(digest)) if digest else True
        self._token = None
        self._valid_until = 0.0
        self._lock = asyncio.Lock()

    async def _request(self, path, *, data=None, payload=None, token=None):
        # No redirect may carry credentials to another endpoint/host.
        if path not in RESPONSE_LIMITS:
            raise ChargerError("Unexpected endpoint")
        is_grid = path == GRID_PATH
        if path == "/api/v1/token":
            expected = {"grant_type": "password", "username": self._username,
                        "password": self._password, "client_id": "me"}
            if data != expected or payload is not None or token is not None:
                raise ChargerError("Unexpected login request")
        elif not valid_token(token) or token != self._token or data is not None:
            raise ChargerError("Unexpected measurement authorization")
        elif is_grid and payload is not None:
            raise ChargerError("Unexpected grid request body")
        elif not is_grid and payload != [{"componentId": "IGULD:SELF"}]:
            raise ChargerError("Unexpected measurement request body")
        # Fixed GET path and query; no general-purpose request or method override.
        method = "GET" if is_grid else "POST"
        params = {"componentId": "Plant:1"} if is_grid else None
        headers = {"Accept": "application/json", "Accept-Encoding": "identity"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            async with self._session.request(
                method, self._base + path, params=params,
                data=data, json=payload, headers=headers,
                ssl=self._ssl, allow_redirects=False, auto_decompress=False,
                timeout=aiohttp.ClientTimeout(total=5 if is_grid else 15),
            ) as response:
                status = response.status
                if status != 200:
                    return status, None
                # Avoid automatic decompression of attacker-controlled data.
                if response.headers.get("Content-Encoding", "identity").lower().strip() != "identity":
                    raise ChargerError("Unexpected response encoding")
                limit = RESPONSE_LIMITS[path]
                if response.content_length is not None and response.content_length > limit:
                    raise ChargerError("Response exceeds size limit")
                raw = bytearray()
                async for chunk in response.content.iter_chunked(16384):
                    if len(raw) + len(chunk) > limit:
                        raise ChargerError("Response exceeds size limit")
                    raw.extend(chunk)
                try:
                    return status, json.loads(raw, object_pairs_hook=unique_json_object)
                except (ValueError, UnicodeError, RecursionError, OverflowError):
                    raise ChargerError("Invalid JSON response") from None
        except (aiohttp.ServerFingerprintMismatch, aiohttp.ClientSSLError):
            raise ChargerCertificateError("TLS verification failed") from None
        except (aiohttp.ClientError, TimeoutError):
            raise ChargerError("Connection to wallbox failed") from None

    async def _login(self):
        self._token = None
        status, response = await self._request("/api/v1/token", data={
            "grant_type": "password",
            "username": self._username,
            "password": self._password,
            "client_id": "me",
        })
        if status in (400, 401, 403):
            raise ChargerAuthError("Login rejected")
        if status != 200 or not isinstance(response, dict):
            raise ChargerError(f"Login failed (HTTP {status})")
        token = response.get("access_token")
        # Reject whitespace/control characters and overlong tokens before
        # constructing Authorization headers or attempting a measurement request.
        if not valid_token(token):
            raise ChargerError("Invalid access token")
        self._token = token
        try:
            expires = float(response.get("expires_in", 0))
        except (ValueError, TypeError, OverflowError):
            expires = 0
        # Unknown expiry: bounded one-hour reuse; known expiry: no longer than 24h.
        if not 0 < expires < float("inf"):
            expires = 3600
        self._valid_until = time.monotonic() + max(1, min(expires, 86400) - 15)

    async def async_read(self):
        async with self._lock:
            if not self._token or time.monotonic() >= self._valid_until:
                await self._login()
            status, payload = await self._request(
                "/api/v1/measurements/live/",
                payload=[{"componentId": "IGULD:SELF"}], token=self._token,
            )
            if status == 401:
                await self._login()
                status, payload = await self._request(
                    "/api/v1/measurements/live/",
                    payload=[{"componentId": "IGULD:SELF"}], token=self._token,
                )
            if status in (401, 403):
                raise ChargerAuthError("Measurement access denied")
            if status != 200:
                raise ChargerError(f"Measurement read failed (HTTP {status})")
            measurements = parse_measurements(payload)
            # This dashboard endpoint is optional: devices/accounts without
            # plant data must still provide all existing charger readings.
            # Do not log response content or retry login for an optional GET.
            try:
                grid_status, grid_payload = await self._request(GRID_PATH, token=self._token)
                if grid_status == 200:
                    measurements.update(parse_gridconnection(grid_payload))
            except ChargerCertificateError:
                # A changed certificate must still block the update.
                raise
            except ChargerError:
                pass
            return measurements
