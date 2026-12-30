"""Credential-free TLS certificate discovery for explicit user confirmation.

A successful CA/hostname validation returns None. For a certificate that the
normal trust store cannot validate, the second handshake obtains its fingerprint
without sending any application data. This fingerprint is NOT automatically
trusted: the config flow must ask for explicit confirmation first.
"""
from __future__ import annotations

import asyncio
import hashlib
import ssl

from .api import ChargerError, normalize_host


async def _handshake(host: str, port: int, context: ssl.SSLContext) -> bytes:
    """Perform a TLS handshake only; no HTTP request or credentials."""
    writer = None
    try:
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(
                host, port, ssl=context, server_hostname=host,
                ssl_handshake_timeout=8,
            ),
            timeout=10,
        )
        ssl_object = writer.get_extra_info("ssl_object")
        if ssl_object is None:
            raise ChargerError("TLS peer certificate unavailable")
        cert = ssl_object.getpeercert(binary_form=True)
        if not cert:
            raise ChargerError("TLS peer certificate unavailable")
        return cert
    finally:
        if writer is not None:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), timeout=2)
            except (OSError, TimeoutError):
                pass


async def discover_fingerprint(host: str, *, port: int = 443, force_pin: bool = False) -> str | None:
    """Return a candidate SHA-256 pin, or None for ordinary verified HTTPS.

    force_pin requests explicit pin approval even when CA verification succeeds.
    """
    host = normalize_host(host).strip("[]")
    # Loading a CA bundle can involve disk I/O; keep it off the HA event loop.
    verified_context = await asyncio.to_thread(ssl.create_default_context)
    try:
        cert = await _handshake(host, port, verified_context)
        return hashlib.sha256(cert).hexdigest() if force_pin else None
    except ssl.SSLCertVerificationError:
        # Discovery only: the flow must still explicitly confirm the resulting pin.
        pass
    except (OSError, TimeoutError):
        raise ChargerError("Certificate discovery failed") from None

    discovery_context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    discovery_context.check_hostname = False
    discovery_context.verify_mode = ssl.CERT_NONE
    try:
        cert = await _handshake(host, port, discovery_context)
    except (OSError, TimeoutError):
        raise ChargerError("Certificate discovery failed") from None
    return hashlib.sha256(cert).hexdigest()


def display_fingerprint(fingerprint: str) -> str:
    """Format a SHA-256 pin in the usual browser certificate display style."""
    return ":".join(fingerprint[i:i+2].upper() for i in range(0, len(fingerprint), 2))
