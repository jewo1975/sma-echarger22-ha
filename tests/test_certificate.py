"""TLS discovery tests with local test certificates, without credentials."""
import asyncio
import hashlib
import pathlib
import ssl
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

package = types.ModuleType("test_echarger_integration")
package.__path__ = [str(pathlib.Path(__file__).parents[1] / "custom_components/sma_echarger22")]
sys.modules[package.__name__] = package

from test_echarger_integration import certificate, api


class CertificateTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        path = pathlib.Path(self.temp.name)
        self.cert, key = path / "cert.pem", path / "key.pem"
        subprocess.run(["openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048",
                        "-keyout", str(key), "-out", str(self.cert), "-days", "1",
                        "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost"],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.fp = hashlib.sha256(ssl.PEM_cert_to_DER_cert(self.cert.read_text())).hexdigest()
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(self.cert, key)
        self.payloads = []
        self.server = await asyncio.start_server(self.handle, "127.0.0.1", 0, ssl=ctx)
        self.port = self.server.sockets[0].getsockname()[1]
        # Failed CA verification is expected on first handshake. Silence only this
        # test's asyncio debug output; never catch application failures.
        self.loop = asyncio.get_running_loop()
        self.old_debug = self.loop.get_debug()
        self.loop.set_debug(False)

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()
        await asyncio.sleep(.05)
        self.loop.set_debug(self.old_debug)
        self.temp.cleanup()

    async def handle(self, reader, writer):
        try:
            self.payloads.append(await asyncio.wait_for(reader.read(4096), timeout=3))
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass

    async def test_untrusted_certificate_discovery(self):
        actual = await certificate.discover_fingerprint("127.0.0.1", port=self.port)
        self.assertEqual(actual, self.fp)
        self.assertTrue(all(payload == b"" for payload in self.payloads))
        self.assertEqual(certificate.display_fingerprint(actual).replace(":", "").lower(), actual)

    async def test_trusted_certificate_needs_no_pin(self):
        ctx = ssl.create_default_context(cafile=str(self.cert))
        with patch.object(certificate.ssl, "create_default_context", return_value=ctx):
            result = await certificate.discover_fingerprint("localhost", port=self.port)
        self.assertIsNone(result)
        self.assertTrue(all(payload == b"" for payload in self.payloads))

    async def test_force_pin_with_trusted_certificate(self):
        ctx = ssl.create_default_context(cafile=str(self.cert))
        with patch.object(certificate.ssl, "create_default_context", return_value=ctx):
            result = await certificate.discover_fingerprint("localhost", port=self.port, force_pin=True)
        self.assertEqual(result, self.fp)
        self.assertTrue(all(payload == b"" for payload in self.payloads))

    async def test_unavailable_host(self):
        self.server.close()
        await self.server.wait_closed()
        with self.assertRaises(api.ChargerError):
            await certificate.discover_fingerprint("127.0.0.1", port=self.port)


if __name__ == "__main__":
    unittest.main()
