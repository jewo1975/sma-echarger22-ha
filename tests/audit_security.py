"""EVC22 v0.3.0 offline security/robustness checks, local TLS mock only.

Run: python3 audit_security.py /path/to/custom_components/sma_echarger22
Requires aiohttp and OpenSSL. Does not connect to a real charger or HA.
All credentials and tokens below are synthetic.
"""
from __future__ import annotations

import asyncio
import hashlib
import gzip
import importlib
import types
import json
import logging
import pathlib
import ssl
import subprocess
import sys
import tempfile
from types import SimpleNamespace

import aiohttp
from aiohttp import web

ROOT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(
    pathlib.Path(__file__).parents[1] / "custom_components/sma_echarger22"
)


package = types.ModuleType("audit_echarger")
package.__path__ = [str(ROOT.resolve())]
sys.modules[package.__name__] = package


def load(name):
    return importlib.import_module(package.__name__ + "." + name)

api = load("api")
diagnostics = load("diagnostics")
USER = "audit-user"
PASSWORD = "SYNTHETIC-PASSWORD-NOT-A-REAL-SECRET"
TOKEN = "SYNTHETIC-TOKEN-NOT-A-REAL-SECRET"


class MockCharger:
    def __init__(self):
        self.items = []
        self.mode = "normal"
        self.payload = [{"channelId": "Measurement.Metering.GridMs.TotWIn.ChaSta",
                         "values": [{"value": 0}]}]

    async def login(self, request):
        self.items.append(("login", await request.post()))
        if self.mode == "redirect_login":
            raise web.HTTPTemporaryRedirect("/trap")
        if self.mode == "remote_error":
            return web.Response(status=500, text=PASSWORD + TOKEN)
        token = TOKEN
        if self.mode == "malformed_token":
            token = TOKEN + "\r\nX-Mock-Header: injected"
        if self.mode == "oversized_token":
            token = TOKEN * 512
        return web.json_response({"access_token": token, "expires_in": 3600})

    async def measurements(self, request):
        self.items.append(("measurements", request.headers.get("Authorization", "")))
        if self.mode == "redirect_read":
            raise web.HTTPPermanentRedirect("/trap")
        if self.mode == "unauthorized":
            return web.Response(status=401)
        if self.mode == "malformed_json":
            return web.Response(body=b"not valid JSON " + PASSWORD.encode())
        if self.mode == "deep_json":
            return web.Response(body=b"[" * 1500 + b"0" + b"]" * 1500)
        if self.mode == "huge_int":
            return web.json_response([{"channelId":"Measurement.GridMs.A.phsA","values":[{"value":10**400}]}])
        if self.mode == "large_response":
            return web.json_response(self.payload + [{"channelId":"padding","extra":"A" * (2*1024*1024),"values":[{"value":0}]}])
        if self.mode == "chunked_response":
            response = web.StreamResponse(headers={"Content-Type": "application/json"})
            await response.prepare(request)
            try:
                for _ in range(40):
                    await response.write(b" " * 16384)
                await response.write_eof()
            except (ConnectionError, RuntimeError):
                pass
            return response
        if self.mode == "compressed_response":
            return web.Response(body=gzip.compress(b" " * (2 * 1024 * 1024)),
                                headers={"Content-Encoding": "gzip"})
        if self.mode == "extreme_energy":
            return web.json_response([{"channelId":"Measurement.Metering.GridMs.TotWhIn.ChaSta","values":[{"value":-1e300}]}])
        return web.json_response(self.payload)

    async def trap(self, request):
        self.items.append(("trap", await request.read()))
        return web.json_response({"trap": True})


async def main():
    outcomes = []

    def result(label, ok, detail):
        outcomes.append({"test": label, "result": "PASS" if ok else "FINDING", "detail": detail})

    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        cert, key = tmp/"cert.pem", tmp/"key.pem"
        subprocess.run(["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048",
                        "-keyout", str(key), "-out", str(cert), "-days", "1",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        fp = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert, key)
        mock = MockCharger()
        app = web.Application()
        access_logger = logging.getLogger('audit_mock_server')
        access_logger.disabled = True
        app.router.add_post("/api/v1/token", mock.login)
        app.router.add_post("/api/v1/measurements/live/", mock.measurements)
        app.router.add_route("*", "/trap", mock.trap)
        runner = web.AppRunner(app, logger=access_logger)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=ctx)
        await site.start()
        port = runner.addresses[0][1]
        try:
            outbound_paths = []
            trace = aiohttp.TraceConfig()
            async def trace_request_start(_session, _context, params):
                outbound_paths.append(params.url.path)
            trace.on_request_start.append(trace_request_start)
            async with aiohttp.ClientSession(trace_configs=[trace]) as session:
                def client(pin=fp):
                    c = api.ChargerClient(session, "127.0.0.1", USER, PASSWORD, pin)
                    # Only use the loopback mock's ephemeral TLS port.
                    c._base = f"https://127.0.0.1:{port}"
                    return c

                def reset(mode):
                    mock.mode = mode
                    mock.items.clear()
                    outbound_paths.clear()

                async def capture(c):
                    try:
                        return await c.async_read(), None
                    except Exception as exc:
                        return None, exc

                reset("normal")
                data, exc = await capture(client())
                result("Valid certificate and authenticated read", exc is None and bool(data), "Successful control case")

                reset("normal")
                _, exc = await capture(client("00"*32))
                result("Incorrect certificate pin", isinstance(exc,api.ChargerCertificateError) and not mock.items,
                       "Server received no HTTP request" if not mock.items else "Unexpected request")

                reset("normal")
                _, exc = await capture(client(""))
                result("Untrusted CA without a pin", isinstance(exc,api.ChargerCertificateError) and not mock.items,
                       "No credentials transmitted" if not mock.items else "Unexpected request")

                for mode in ("redirect_login","redirect_read"):
                    reset(mode)
                    _, exc = await capture(client())
                    result(f"Redirect blocked: {mode}", isinstance(exc,api.ChargerError) and all(t!="trap" for t,_ in mock.items),
                           "Redirect target received no request")

                reset("normal")
                try:
                    await client()._request("/api/v1/parameters/write", data={"value":99})
                except api.ChargerError:
                    ok = not mock.items
                else:
                    ok = False
                result("Non-allowlisted endpoint", ok, "No request to a write endpoint")

                reset("unauthorized")
                _, exc = await capture(client())
                result("Persistent HTTP 401", isinstance(exc,api.ChargerAuthError) and [t for t,_ in mock.items]==["login","measurements","login","measurements"],
                       "One retry only, then authentication failure")

                for mode in ("remote_error","malformed_json"):
                    reset(mode)
                    _, exc = await capture(client())
                    result(f"Secret-safe exception: {mode}", isinstance(exc,api.ChargerError) and PASSWORD not in str(exc) and TOKEN not in str(exc),
                           "Exception did not echo synthetic credentials or token")

                reset("malformed_token")
                _, exc = await capture(client())
                msg = type(exc).__name__ if exc else "no exception"
                result("Token containing CR/LF", isinstance(exc,api.ChargerError) and not any(t=="measurements" for t,_ in mock.items),
                       f"{msg}; HTTP library blocked the malformed header, but client must sanitize the error" if not isinstance(exc,api.ChargerError) else "Rejected with sanitized exception")

                reset("oversized_token")
                _, exc = await capture(client())
                result("Oversized bearer token", isinstance(exc,api.ChargerError) and "/api/v1/measurements/live/" not in outbound_paths,
                       "No explicit token size check; measurement request was attempted, server-side HTTP size limit rejected it" if "/api/v1/measurements/live/" in outbound_paths else type(exc).__name__)

                for mode in ("deep_json","huge_int"):
                    reset(mode)
                    _, exc = await capture(client())
                    result(f"Malformed numeric/JSON data: {mode}", isinstance(exc,api.ChargerError),
                           f"Client raised {type(exc).__name__ if exc else 'no exception'}")

                reset("large_response")
                data, exc = await capture(client())
                result("Response-size limit", isinstance(exc,api.ChargerError), "A 2 MiB padded response was accepted; client has no application-level limit" if exc is None else type(exc).__name__)

                for mode in ("chunked_response", "compressed_response"):
                    reset(mode)
                    _, exc = await capture(client())
                    result(f"Bounded response: {mode}", isinstance(exc,api.ChargerError),
                           type(exc).__name__)

                reset("extreme_energy")
                data, exc = await capture(client())
                result("Extreme invalid energy reading", isinstance(exc,api.ChargerError),
                       "A negative out-of-range energy value was accepted" if exc is None else type(exc).__name__)

                reset("normal")
                diag = await diagnostics.async_get_config_entry_diagnostics(None, SimpleNamespace(
                    data={"password": PASSWORD, "access_token":TOKEN},
                    runtime_data=SimpleNamespace(last_update_success=True,data={"Measurement.GridMs.PhV.phsA":230})))
                result("Diagnostics keep configuration secrets out", PASSWORD not in json.dumps(diag) and TOKEN not in json.dumps(diag),
                       "Only measurement names and metadata returned")
                diag = await diagnostics.async_get_config_entry_diagnostics(None, SimpleNamespace(
                    runtime_data=SimpleNamespace(last_update_success=True,data={"SYNTHETIC-DEVICE-PROVIDED-SECRET":1})))
                result("Diagnostics reject unrecognized channel names", "SYNTHETIC-DEVICE-PROVIDED-SECRET" not in json.dumps(diag),
                       "Only known channel names may occur in diagnostics")
        finally:
            await runner.cleanup()

    for item in outcomes:
        print(f"{item['result']:7} {item['test']}: {item['detail']}")
    print(f"Total: {len(outcomes)}; passed: {sum(i['result']=='PASS' for i in outcomes)}; findings: {sum(i['result']=='FINDING' for i in outcomes)}")
    if any(i["result"] != "PASS" for i in outcomes):
        raise SystemExit(1)

if __name__ == "__main__":
    asyncio.run(main())
