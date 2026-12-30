"""Configuration and reauthentication flow with explicit certificate approval."""
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .api import (
    ChargerAuthError, ChargerCertificateError, ChargerClient, ChargerError,
    normalize_fingerprint, normalize_host, validate_credentials,
)
from .certificate import discover_fingerprint, display_fingerprint
from .const import DOMAIN, CONF_FINGERPRINT, CONF_INTERVAL, DEFAULT_INTERVAL, validate_interval

CONF_TRUST = "trust_certificate"


def schema(defaults=None, *, fixed_host=False):
    defaults = defaults or {}
    fields = {}
    if not fixed_host:
        fields[vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, ""))] = str
    fields[vol.Required(CONF_USERNAME, default=defaults.get(CONF_USERNAME, ""))] = str
    fields[vol.Required(CONF_PASSWORD)] = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
    fields[vol.Required(CONF_INTERVAL, default=defaults.get(CONF_INTERVAL, DEFAULT_INTERVAL))] = vol.All(vol.Coerce(int), vol.Range(min=10, max=300))
    return vol.Schema(fields)


class SMAeChargerConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    _pending_data = None
    _pending_step = None
    _previous_fingerprint = ""

    @staticmethod
    def _normalize(data):
        data = dict(data)
        data[CONF_HOST] = normalize_host(data.get(CONF_HOST)).strip("[]")
        validate_credentials(data.get(CONF_USERNAME), data.get(CONF_PASSWORD))
        data[CONF_INTERVAL] = validate_interval(data.get(CONF_INTERVAL, DEFAULT_INTERVAL))
        return data

    async def _validate_login(self, data):
        client = ChargerClient(
            async_get_clientsession(self.hass), data[CONF_HOST],
            data[CONF_USERNAME], data[CONF_PASSWORD], data[CONF_FINGERPRINT],
        )
        await client.async_read()

    def _entry_for_step(self, step):
        if step == "reauth_confirm":
            return self._get_reauth_entry()
        if step == "reconfigure":
            return self._get_reconfigure_entry()
        return None

    def _show_settings(self, step, defaults=None, error=None):
        entry = self._entry_for_step(step)
        defaults = defaults if defaults is not None else (entry.data if entry else {})
        return self.async_show_form(
            step_id=step,
            data_schema=schema(defaults, fixed_host=entry is not None),
            errors={"base": error} if error else {},
        )

    def _finish(self, step, data):
        if step == "user":
            return self.async_create_entry(title="SMA eCharger 22", data=data)
        reason = "reauth_successful" if step == "reauth_confirm" else "reconfigure_successful"
        return self.async_update_reload_and_abort(
            self._entry_for_step(step), data_updates=data, reason=reason,
        )

    async def _handle_settings(self, step, user_input):
        if user_input is None:
            return self._show_settings(step)
        entry = self._entry_for_step(step)
        # Accept only settings fields; never accept an injected pin or host change.
        merged = {key: value for key, value in (entry.data if entry else {}).items()
                  if key in (CONF_HOST, CONF_USERNAME, CONF_PASSWORD, CONF_INTERVAL)}
        merged.pop(CONF_PASSWORD, None)
        for key in (CONF_USERNAME, CONF_PASSWORD, CONF_INTERVAL):
            if key in user_input:
                merged[key] = user_input[key]
        if entry is None and CONF_HOST in user_input:
            merged[CONF_HOST] = user_input[CONF_HOST]
        self._pending_data = None
        self._pending_step = None
        self._previous_fingerprint = ""
        try:
            data = self._normalize(merged)
            if step == "user":
                await self.async_set_unique_id(data[CONF_HOST])
                self._abort_if_unique_id_configured()
            if entry:
                self._previous_fingerprint = normalize_fingerprint(entry.data.get(CONF_FINGERPRINT, ""))
            # Every explicit configuration flow confirms the detected certificate.
            # The TLS probe sends neither credentials nor HTTP data.
            candidate = await discover_fingerprint(data[CONF_HOST], force_pin=True)
            if not candidate:
                raise ChargerCertificateError("Certificate unavailable")
            candidate = normalize_fingerprint(candidate)
            if not candidate:
                raise ChargerCertificateError("Certificate unavailable")
            self._pending_data = {**data, CONF_FINGERPRINT: candidate}
            self._pending_step = step
            return self._show_certificate()
        except ValueError:
            error = "invalid_input"
        except ChargerCertificateError:
            error = "certificate_error"
        except ChargerAuthError:
            error = "invalid_auth"
        except ChargerError:
            error = "cannot_connect"
        return self._show_settings(step, merged, error)

    def _show_certificate(self):
        data = self._pending_data
        return self.async_show_form(
            step_id="confirm_certificate",
            data_schema=vol.Schema({vol.Required(CONF_TRUST, default=False): bool}),
            description_placeholders={
                "host": data[CONF_HOST],
                "fingerprint": display_fingerprint(data[CONF_FINGERPRINT]),
                "previous_fingerprint": display_fingerprint(self._previous_fingerprint) or "—",
            },
        )

    async def async_step_confirm_certificate(self, user_input=None):
        if self._pending_data is None or self._pending_step is None:
            return self.async_abort(reason="certificate_confirmation_expired")
        if user_input is None:
            return self._show_certificate()
        data = self._pending_data
        step = self._pending_step
        # Always clear temporary credentials/approval after this decision.
        self._pending_data = None
        self._pending_step = None
        self._previous_fingerprint = ""
        if user_input.get(CONF_TRUST) is not True:
            if step == "user":
                return self.async_abort(reason="certificate_not_confirmed")
            return self._show_settings(step, error="certificate_not_confirmed")
        try:
            # TLS pin is independently verified on the actual login connection.
            # A different peer will fail before sending credentials.
            await self._validate_login(data)
        except ChargerCertificateError:
            error = "certificate_error"
            data[CONF_FINGERPRINT] = ""
        except ChargerAuthError:
            error = "invalid_auth"
        except ChargerError:
            error = "cannot_connect"
        else:
            return self._finish(step, data)
        return self._show_settings(step, data, error)

    async def async_step_user(self, user_input=None):
        return await self._handle_settings("user", user_input)

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._handle_settings("reauth_confirm", user_input)

    async def async_step_reconfigure(self, user_input=None):
        return await self._handle_settings("reconfigure", user_input)
