"""Tests the exact three allowed API endpoints against a local TLS mock."""
import importlib.util
import pathlib
import tempfile
import ssl
import subprocess
import hashlib
import unittest
from aiohttp import web, ClientSession

spec = importlib.util.spec_from_file_location("charger_api", pathlib.Path(__file__).parents[1] / "custom_components/sma_echarger22/api.py")
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)

def grid_reading(label, unit, value):
    return {"labelTagId": label, "value": {"unitTagId": unit, "value": value}}


def grid_payload(power=-863.3):
    return [
        {"labelTagId":2113, "keyValues":[
            grid_reading(3049, 18, power),
            grid_reading(3050, 16, 423.8),
            grid_reading(254, 7, 50.006),
            grid_reading(1401, 302, .898),
        ]},
        {"labelTagId":40333, "keyValues":[
            grid_reading(325, 14, 228.521),
            grid_reading(327, 14, 227.88),
            grid_reading(329, 14, 229.47),
        ]},
    ]


class APITest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        path = pathlib.Path(self.temp.name)
        cert, key = path / "cert.pem", path / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048", "-keyout", str(key), "-out", str(cert), "-days", "1", "-subj", "/CN=localhost"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.fp = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert, key)
        app = web.Application()
        app.router.add_post("/api/v1/token", self.login)
        app.router.add_post("/api/v1/measurements/live/", self.read)
        app.router.add_get(api.GRID_PATH, self.grid)
        app.router.add_route("*", "/trap", self.trap)
        self.logins = self.reads = self.grid_reads = self.trap_reads = 0
        self.grid_mode = "normal"
        self.grid_power = -863.3
        self.token_mode = "normal"
        self.live_mode = "normal"
        self.reject = False
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0, ssl_context=ctx)
        await site.start()
        self.port = self.runner.addresses[0][1]
        self.session = ClientSession()
        self.client = api.ChargerClient(self.session, "127.0.0.1", "demo", "test-password", self.fp)
        # Production accepts only hostnames/IPs and HTTPS default port. Tests use an ephemeral port.
        self.client._base = f"https://127.0.0.1:{self.port}"

    async def asyncTearDown(self):
        await self.session.close()
        await self.runner.cleanup()
        self.temp.cleanup()

    async def login(self, request):
        form = await request.post()
        assert form["grant_type"] == "password"
        assert form["client_id"] == "me"
        self.logins += 1
        if form["username"] != "demo" or form["password"] != "test-password":
            return web.Response(status=400)
        if self.token_mode == "duplicate":
            return web.Response(body=b'{"access_token":"SECRET","access_token":"OTHER"}')
        if self.token_mode == "unknown_expiry":
            return web.json_response({"access_token": f"token-{self.logins}"})
        return web.json_response({"access_token": f"token-{self.logins}", "expires_in": 3600})

    async def read(self, request):
        self.reads += 1
        assert await request.json() == [{"componentId":"IGULD:SELF"}]
        assert request.headers["Authorization"] == f"Bearer token-{self.logins}"
        if self.reject:
            self.reject = False
            return web.Response(status=401)
        if self.live_mode == "duplicate_json":
            return web.Response(body=b'[{"channelId":"Measurement.GridMs.A.phsA","values":[{"value":0,"value":16}]}]')
        return web.json_response([
            {"channelId":"Measurement.Metering.GridMs.TotWIn.ChaSta","values":[{"value":0}]},
            {"channelId":"Measurement.Metering.GridMs.TotWhIn.ChaSta","values":[{"value":2037187.5}]},
            {"channelId":"missing","values":[{"value":"NaN"}]},
            {"channelId":"empty","values":[]},
        ])

    async def grid(self, request):
        self.grid_reads += 1
        assert request.method == "GET"
        assert dict(request.query) == {"componentId":"Plant:1"}
        assert request.headers["Authorization"] == f"Bearer token-{self.logins}"
        assert not await request.read()
        if isinstance(self.grid_mode, int):
            return web.Response(status=self.grid_mode)
        if self.grid_mode == "redirect":
            raise web.HTTPTemporaryRedirect("/trap")
        if self.grid_mode == "malformed":
            return web.Response(body=b"not JSON")
        if self.grid_mode == "oversize":
            return web.Response(body=b" " * (64 * 1024 + 1))
        if self.grid_mode == "missing":
            return web.json_response([])
        return web.json_response(grid_payload(self.grid_power))

    async def trap(self, request):
        self.trap_reads += 1
        return web.Response(status=200)

    async def test_grid_reads_observed_values_and_reuses_login(self):
        result = await self.client.async_read()
        self.assertEqual(api.GRID_KEYS & result.keys(), api.GRID_KEYS)
        self.assertEqual(result[api.GRID_POWER], -863.3)
        self.assertEqual(result["GridConnection.reactive_power"], 423.8)
        self.assertEqual(result["GridConnection.frequency"], 50.006)
        self.assertEqual(result["GridConnection.displacement_factor"], .898)
        self.assertEqual(result["GridConnection.voltage_l1"], 228.521)
        self.assertEqual(result["GridConnection.voltage_l2"], 227.88)
        self.assertEqual(result["GridConnection.voltage_l3"], 229.47)
        self.assertEqual(api.grid_import(result), 863.3)
        self.assertEqual(api.grid_export(result), 0)
        self.grid_power = 1017
        result = await self.client.async_read()
        self.assertEqual(api.grid_import(result), 0)
        self.assertEqual(api.grid_export(result), 1017)
        self.grid_power = 0
        result = await self.client.async_read()
        self.assertEqual(api.grid_import(result), 0)
        self.assertEqual(api.grid_export(result), 0)
        self.assertEqual((self.logins, self.grid_reads), (1, 3))

    async def test_grid_failure_preserves_wallbox_and_clears_old_grid_values(self):
        await self.client.async_read()
        for mode in (401, 403, 404, 500, "redirect", "malformed", "oversize", "missing"):
            with self.subTest(mode=mode):
                self.grid_mode = mode
                result = await self.client.async_read()
                self.assertEqual(result["Measurement.Metering.GridMs.TotWIn.ChaSta"], 0)
                self.assertFalse(api.GRID_KEYS & result.keys())
                self.assertIsNone(api.grid_import(result))
                self.assertIsNone(api.grid_export(result))
        self.assertEqual(self.logins, 1)
        self.assertEqual(self.trap_reads, 0)
        self.grid_mode = "normal"
        self.assertEqual((await self.client.async_read())[api.GRID_POWER], -863.3)

    async def test_grid_path_method_and_query_are_fixed(self):
        for path in (api.GRID_PATH+"?componentId=Other", "/api/v1/widgets/other", "/api/v1/parameters"):
            with self.assertRaises(api.ChargerError):
                await self.client._request(path)
        with self.assertRaises(api.ChargerError):
            await self.client._request(api.GRID_PATH, payload={"componentId":"Other"})
        self.assertEqual(self.grid_reads, 0)

    def test_grid_parser_validates_labels_units_bounds_and_duplicates(self):
        for invalid in ("NaN", None, True, float("nan"), 10**400, -1e300):
            with self.subTest(invalid=invalid):
                result = api.parse_gridconnection(grid_payload(invalid))
                self.assertNotIn(api.GRID_POWER, result)
                self.assertEqual(len(result), 6)
        payload = grid_payload()
        payload[0]["keyValues"][0]["value"]["unitTagId"] = 16
        payload[1]["keyValues"].append(grid_reading(325, 14, 230))
        payload[0]["keyValues"].append(grid_reading(999, 18, 123))
        payload[0]["keyValues"].append(grid_reading(327, 14, 230))
        result = api.parse_gridconnection(payload)
        self.assertNotIn(api.GRID_POWER, result)
        self.assertNotIn("GridConnection.voltage_l1", result)
        self.assertEqual(result["GridConnection.voltage_l2"], 227.88)
        self.assertEqual(len(result), 5)
        self.assertEqual(api.parse_gridconnection({"labelTagId":2113}), {})
        self.assertEqual(api.parse_gridconnection([None, {}, {"labelTagId":[], "keyValues":[]}]), {})

    async def test_login_read_reuse_and_reauth(self):
        result = await self.client.async_read()
        self.assertEqual(result["Measurement.Metering.GridMs.TotWIn.ChaSta"], 0)
        self.assertEqual(result["Measurement.Metering.GridMs.TotWhIn.ChaSta"], 2037187.5)
        self.assertNotIn("missing", result)
        self.assertNotIn("empty", result)
        await self.client.async_read()
        self.assertEqual(self.logins, 1)
        self.reject = True
        await self.client.async_read()
        self.assertEqual(self.logins, 2)
        self.assertEqual(self.reads, 4)
        self.assertEqual(self.grid_reads, 3)

    async def test_wrong_certificate_never_logs_in(self):
        self.client._ssl = api.aiohttp.Fingerprint(bytes(32))
        with self.assertRaises(api.ChargerCertificateError):
            await self.client.async_read()
        self.assertEqual(self.logins, 0)
        self.assertEqual(self.grid_reads, 0)

    async def test_wrong_password(self):
        self.client._password = "wrong"
        with self.assertRaises(api.ChargerAuthError):
            await self.client.async_read()
        self.assertEqual(self.reads, 0)

    def test_validation(self):
        self.assertEqual(api.normalize_host(" 192.0.2.10 "), "192.0.2.10")
        for host in ("http://example.com", "host/path", "example.com:443", ""):
            with self.assertRaises(ValueError):
                api.normalize_host(host)
        self.assertEqual(api.normalize_fingerprint("AA:"*31+"AA"), "aa"*32)
        with self.assertRaises(ValueError):
            api.normalize_fingerprint("xyz")
        self.assertEqual(api.parse_measurements([{"channelId":"Measurement.GridMs.A.phsA","values":[{"value":0}]}]), {"Measurement.GridMs.A.phsA":0})
        with self.assertRaises(api.ChargerError):
            api.parse_measurements([{"channelId":"Measurement.GridMs.A.phsA","values":[{"value":float("nan")}]}])

    def test_hardened_host_and_credential_validation(self):
        for bad in ("user@example.local", "example..local", "-x.local", "x-.local",
                    "https://example.local", "example.local?x=1", "example.local#x",
                    "fe80::1%eth0", "127.1", "0x7f000001", "[192.0.2.1]",
                    "a"*64+".local", None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                api.normalize_host(bad)
        self.assertEqual(api.normalize_host("SMA-123.local"), "sma-123.local")
        self.assertEqual(api.normalize_host("[2001:db8::1]"), "[2001:db8::1]")
        for user, pw in ((None,"p"), ("","p"), ("u",""), ("u", "p"*1025),
                         ("u"*257, "p"), ("u", "\ud800")):
            with self.subTest(), self.assertRaises(ValueError):
                api.validate_credentials(user, pw)
        for pin in (None, "ab"*129):
            with self.assertRaises(ValueError):
                api.normalize_fingerprint(pin)

    async def test_duplicate_json_rejected_before_credentials_used(self):
        self.token_mode = "duplicate"
        with self.assertRaises(api.ChargerError) as error:
            await self.client.async_read()
        self.assertNotIn("SECRET", str(error.exception))
        self.assertEqual((self.reads, self.grid_reads), (0, 0))

    async def test_duplicate_measurement_object_rejected(self):
        self.live_mode = "duplicate_json"
        with self.assertRaises(api.ChargerError):
            await self.client.async_read()
        self.assertEqual(self.grid_reads, 0)

    def test_duplicate_channels_do_not_produce_ambiguous_values(self):
        channel = "Measurement.GridMs.A.phsA"
        other = "Measurement.GridMs.W.phsA"
        def item(key, number):
            return {"channelId":key,"values":[{"value":number}]}
        result = api.parse_measurements([item(channel, 0),item(channel,-16),item(channel,-8),item(other,0)])
        self.assertEqual(result, {other:0})
        with self.assertRaises(api.ChargerError):
            api.parse_measurements([item(channel,0),item(channel,-16)])

    async def test_no_arbitrary_query_body_or_unexpected_authorization(self):
        await self.client.async_read()
        old = (self.logins, self.reads, self.grid_reads)
        for path, args in (
            ("/api/v1/token", {"data":{"password":"x"}}),
            ("/api/v1/measurements/live/", {"payload":[{"componentId":"OTHER"}],"token":self.client._token}),
            ("/api/v1/measurements/live/", {"payload":[{"componentId":"IGULD:SELF"}],"token":"other"}),
            (api.GRID_PATH, {"token":"invalid"}),
            (api.GRID_PATH, {"token":self.client._token, "payload":[]}),
        ):
            with self.subTest(), self.assertRaises(api.ChargerError):
                await self.client._request(path, **args)
        self.assertEqual((self.logins, self.reads, self.grid_reads), old)

    async def test_unknown_token_expiry_is_bounded(self):
        import time
        self.token_mode = "unknown_expiry"
        await self.client.async_read()
        self.assertGreater(self.client._valid_until, time.monotonic())
        self.assertLessEqual(self.client._valid_until - time.monotonic(), 3600)

    def test_allowed_channels_and_limits(self):
        def row(channel, value):
            return {"channelId": channel, "values": [{"value": value}]}
        current = "Measurement.GridMs.A.phsA"
        power = "Measurement.GridMs.W.phsA"
        energy = "Measurement.Metering.GridMs.TotWhIn.ChaSta"
        code = "Measurement.Operation.EVeh.ChaStt"
        for invalid in (-1, 10**400, 1e300, float("nan"), True, "123"):
            with self.subTest(invalid=invalid):
                self.assertEqual(api.parse_measurements([
                    row(energy, invalid), row(current, -0.037), row(power, -0.3),
                    row("unrecognized-channel", 123), row(code, 200111.5),
                ]), {current:-0.037, power:-0.3})
        self.assertEqual(api.parse_measurements([row(energy, 2037187.5)]), {energy:2037187.5})

if __name__ == "__main__":
    unittest.main()
