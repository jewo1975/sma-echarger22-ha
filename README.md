# SMA eCharger 22 for Home Assistant

[Deutsch / German documentation](README.de.md)

![Independent community icon](custom_components/sma_echarger22/brand/icon.png)

**Created with AI and tested on real hardware by the maintainer. Mit KI erstellt.**

Independent MIT-licensed community integration maintained by [jewo1975](https://github.com/jewo1975). It is neither affiliated with nor endorsed by SMA or Home Assistant.

## What it does

Read your SMA eCharger 22 locally over HTTPS in Home Assistant. No cloud account, no Modbus configuration and no control or write actions.

| Device | Entities |
|---|---:|
| SMA eCharger 22 | 39 |
| SMA grid connection point | 9 |
| Total | 48 |

- Charging power, energy (kWh), status, charging session energy, connected/charging state, phase currents and voltages, power factor and other diagnostics.
- Grid active power, import and export (both nonnegative), reactive power, grid frequency, phase voltages, displacement factor, if the charger exposes plant data.
- Grid sign convention observed on the tested device: negative = import, positive = export.
- A single driver polls the local wallbox; the optional grid request uses the same authenticated session.
- Missing or invalid values are not silently replaced with zero.

## Compatibility and status

Tested hardware: SMA eCharger 22 (EVC22-3AC-20, firmware 2.7.31.R) with a Sunny Home Manager 2.0. Version 0.3.0 was confirmed on real HAOS with all 48 entities. For 0.3.1 the maintainer also reported successful live single-phase charging, grid readings and diagnostic/status updates, with no new errors observed. This is an early community release, not a fully certified product. Other firmware, devices and configurations haven't been verified. Three-phase, single-phase surplus charging, paused and disconnected states have been observed on real hardware. Plant telemetry is optional and may be absent on other configurations. Two-phase charging is simulated in tests.

For the first Marketplace release, the minimum Home Assistant version is conservatively set to 2026.12.0. Older versions aren't supported without additional testing.

## Installation

<!-- MARKDOWN FOR GITHUB ONLY -->
[![Open in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=jewo1975&repository=sma-echarger22-ha&category=integration)
<!-- MARKDOWN FOR GITHUB ONLY -->

Open Settings → Marketplace → Add from link and enter `https://github.com/jewo1975/sma-echarger22-ha`; select Integration. A GitHub connection in the Marketplace is needed for custom repositories not yet listed in the default catalog. Download the integration and restart if requested.

For a manual installation copy the entire `custom_components/sma_echarger22` folder into your Home Assistant configuration directory and restart. Back up your HA configuration before updates. Existing users keep the same domain and entity unique IDs; do not remove your existing entry.

## Setup

1. Open Settings → Devices & services → Add integration → SMA eCharger 22.
2. Enter the local wallbox IP address or hostname, local SMA username and password. Default polling interval is ten seconds.
3. Compare the detected SHA-256 fingerprint with a trusted reference for your wallbox (e.g. the previously independently verified certificate in the browser). Only approve if it matches. Credentials are sent only after approval.
4. The integration creates the wallbox device and a separate grid connection point device.

For manual reconfiguration and reauthentication, certificate approval is explicitly requested again. Ordinary HA restarts reuse the stored fingerprint. A certificate change blocks access until the new identity has been verified and accepted. No permanent "disable SSL verification" option is provided. If a plant endpoint is unavailable, the charger readings remain usable.

## Security and privacy

No control services, write endpoints or remote access are exposed by this integration. The only paths used on the administrator-configured HTTPS host are POST login, POST read-only live measurements and GET grid connection widget with a fixed query. See [SECURITY.md](SECURITY.md) for limitations and reporting. Never forward port 443 from the internet to your wallbox just to use this integration. Use a least-privilege local SMA user where supported and protect your HA configuration and backups, which normally contain the credentials.

A user-confirmed pinned SHA-256 fingerprint verifies certificate identity; public CA, hostname and expiry validation are not used in pinned mode. First-time approval needs an independent trusted reference. Diagnostics provide known channel names and update status only, not readings or credentials. General network policy, firmware security and Home Assistant security are outside the integration's control.

## Tests

```sh
python3 -m pip install "aiohttp>=3.14,<4"
python3 -m unittest discover -s tests -v
python3 tests/audit_security.py
```

OpenSSL is required for offline local TLS mocks. For 0.3.1, 39 functional/config-flow tests and 19 security regression cases passed locally. The official GitHub Marketplace validation and hassfest checks passed, as did the offline test matrix on Python 3.12, 3.13 and 3.14. A live hardware smoke test was also successful, as reported by the maintainer. See [GitHub Actions](https://github.com/jewo1975/sma-echarger22-ha/actions). No third-party security certification or penetration test of SMA firmware is claimed.

[Detailed German documentation and channel mapping](README.de.md) · [Changelog](CHANGELOG.md) · [Security report](SECURITY-AUDIT.md) · [MIT license](LICENSE).
