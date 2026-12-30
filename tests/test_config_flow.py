"""Flow logic smoke tests using minimal HA/voluptuous interface stubs.

These are not a substitute for running the integration in Home Assistant.
"""
import importlib
import pathlib
import sys
import types
import unittest
from unittest.mock import AsyncMock, patch

def module(name, **attrs):
    result = types.ModuleType(name)
    result.__dict__.update(attrs)
    return result

class FakeFlow:
    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__()

    async def async_set_unique_id(self, value):
        self.unique_id = value

    def _abort_if_unique_id_configured(self):
        pass

    def async_show_form(self, **kwargs):
        return {"type":"form", **kwargs}

    def async_abort(self, **kwargs):
        return {"type":"abort", **kwargs}

    def async_create_entry(self, **kwargs):
        return {"type":"create_entry", **kwargs}

    def async_update_reload_and_abort(self, entry, **kwargs):
        return {"type":"update_entry", "entry":entry, **kwargs}

    def _get_reauth_entry(self):
        return self.entry

    def _get_reconfigure_entry(self):
        return self.entry

package_name = "flow_test_echarger"
package = module(package_name, __path__=[
    str(pathlib.Path(__file__).parents[1] / "custom_components/sma_echarger22")
])
vol = module("voluptuous", Required=lambda key, **kw: key, Optional=lambda key, **kw:key,
             All=lambda *args: args, Coerce=lambda *args: args, Range=lambda **kw: kw, Schema=lambda obj: obj)
cfg = module("homeassistant.config_entries", ConfigFlow=FakeFlow)
ha = module("homeassistant", config_entries=cfg)
mods = {
    package_name: package,
    "voluptuous": vol, "homeassistant": ha, "homeassistant.config_entries": cfg,
    "homeassistant.const":module("homeassistant.const", CONF_HOST="host", CONF_USERNAME="username", CONF_PASSWORD="password"),
    "homeassistant.helpers":module("homeassistant.helpers"),
    "homeassistant.helpers.aiohttp_client":module("homeassistant.helpers.aiohttp_client", async_get_clientsession=lambda _:None),
    "homeassistant.helpers.selector":module("homeassistant.helpers.selector", TextSelector=lambda config: config, TextSelectorConfig=lambda **kw:kw, TextSelectorType=types.SimpleNamespace(PASSWORD="password")),
}
with patch.dict(sys.modules, mods):
    flow_module = importlib.import_module(package_name+".config_flow")

FP = "ab" * 32
FORM = {"host": "192.0.2.10", "username":"test", "password":"not-real", "interval":10}

class ConfigFlowTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.flow = flow_module.SMAeChargerConfigFlow()
        self.flow._validate_login = AsyncMock()
        p = patch.object(flow_module, "discover_fingerprint", new=AsyncMock(return_value=FP))
        self.probe = p.start()
        self.addCleanup(p.stop)

    async def test_invalid_inputs_never_probe_or_login(self):
        for invalid in ({"host":"https://example.com"}, {"password":""},
                        {"username":" "}, {"interval":0}, {"interval":301},
                        {"interval":True}, {"password":"p"*1025}):
            result = await self.flow.async_step_user({**FORM, **invalid})
            self.assertEqual(result["errors"]["base"], "invalid_input")
        self.probe.assert_not_awaited()
        self.flow._validate_login.assert_not_awaited()

    async def test_reconfigure_requires_password_and_cannot_change_host(self):
        self.flow.entry = types.SimpleNamespace(data={**FORM,"fingerprint":FP})
        result = await self.flow.async_step_reconfigure({"username":"test","interval":10})
        self.assertEqual(result["errors"]["base"], "invalid_input")
        self.probe.assert_not_awaited()
        result = await self.flow.async_step_reconfigure({**FORM,"host":"another.local"})
        self.assertEqual(result["step_id"], "confirm_certificate")
        self.probe.assert_awaited_once_with(FORM["host"], force_pin=True)
        self.flow._validate_login.assert_not_awaited()

    async def test_untrusted_waits_for_explicit_confirmation(self):
        first = await self.flow.async_step_user(FORM)
        self.assertEqual(first["step_id"], "confirm_certificate")
        self.assertEqual(first["description_placeholders"]["fingerprint"], ":".join(["AB"]*32))
        self.assertNotIn(FORM["password"], str(first))
        self.flow._validate_login.assert_not_awaited()
        result = await self.flow.async_step_confirm_certificate({"trust_certificate":True})
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["data"]["fingerprint"], FP)
        self.flow._validate_login.assert_awaited_once()
        self.assertIsNone(self.flow._pending_data)

    async def test_declined_certificate_does_not_login(self):
        await self.flow.async_step_user(FORM)
        result = await self.flow.async_step_confirm_certificate({"trust_certificate":False})
        self.assertEqual(result["reason"], "certificate_not_confirmed")
        self.flow._validate_login.assert_not_awaited()
        self.assertIsNone(self.flow._pending_data)

    async def test_missing_candidate_fails_closed(self):
        self.probe.return_value = None
        result = await self.flow.async_step_user(FORM)
        self.assertEqual(result["errors"]["base"], "certificate_error")
        self.flow._validate_login.assert_not_awaited()

    async def test_injected_pin_cannot_bypass_confirmation(self):
        result = await self.flow.async_step_user({**FORM, "fingerprint":"cd"*32})
        self.assertEqual(result["step_id"],"confirm_certificate")
        self.probe.assert_awaited_once_with(FORM["host"], force_pin=True)
        self.flow._validate_login.assert_not_awaited()

    async def test_certificate_changes_before_login(self):
        await self.flow.async_step_user(FORM)
        self.flow._validate_login.side_effect = flow_module.ChargerCertificateError("mismatch")
        result = await self.flow.async_step_confirm_certificate({"trust_certificate":True})
        self.assertEqual(result["type"],"form")
        self.assertEqual(result["errors"]["base"], "certificate_error")
        self.assertIsNone(self.flow._pending_data)

    async def test_reconfigure_always_confirms_even_when_same(self):
        self.flow.entry = types.SimpleNamespace(data={**FORM, "fingerprint": FP})
        form = await self.flow.async_step_reconfigure()
        self.assertNotIn("rediscover_certificate", form["data_schema"])
        self.assertNotIn("fingerprint", form["data_schema"])
        result = await self.flow.async_step_reconfigure({k:v for k,v in FORM.items() if k != "host"})
        self.assertEqual(result["step_id"], "confirm_certificate")
        self.assertEqual(result["description_placeholders"]["previous_fingerprint"], ":".join(["AB"]*32))
        self.probe.assert_awaited_once_with(FORM["host"], force_pin=True)
        self.flow._validate_login.assert_not_awaited()
        result = await self.flow.async_step_confirm_certificate({"trust_certificate": True})
        self.assertEqual(result["data_updates"]["fingerprint"], FP)

    async def test_declined_new_pin_preserves_old_pin(self):
        old = "cd"*32
        self.flow.entry = types.SimpleNamespace(data={**FORM, "fingerprint":old})
        result = await self.flow.async_step_reconfigure(FORM)
        self.assertEqual(result["description_placeholders"]["previous_fingerprint"], ":".join(["CD"]*32))
        result = await self.flow.async_step_confirm_certificate({"trust_certificate":False})
        self.assertEqual(result["errors"]["base"], "certificate_not_confirmed")
        self.assertEqual(self.flow.entry.data["fingerprint"], old)
        self.flow._validate_login.assert_not_awaited()

    async def test_reauth_also_confirms(self):
        self.flow.entry = types.SimpleNamespace(data={**FORM, "fingerprint": FP})
        result = await self.flow.async_step_reauth_confirm(FORM)
        self.assertEqual(result["step_id"], "confirm_certificate")
        self.flow._validate_login.assert_not_awaited()
        result = await self.flow.async_step_confirm_certificate({"trust_certificate":True})
        self.assertEqual(result["reason"], "reauth_successful")

    async def test_replace_pin_in_existing_entry(self):
        self.flow.entry = types.SimpleNamespace(data={**FORM,"fingerprint":"cd"*32})
        result = await self.flow.async_step_reconfigure({k:v for k,v in FORM.items() if k != "host"})
        self.assertEqual(result["step_id"],"confirm_certificate")
        self.flow._validate_login.assert_not_awaited()
        result = await self.flow.async_step_confirm_certificate({"trust_certificate":True})
        self.assertEqual(result["type"],"update_entry")
        self.assertIs(result["entry"],self.flow.entry)
        self.assertEqual(result["data_updates"]["fingerprint"],FP)

if __name__ == "__main__":
    unittest.main()
