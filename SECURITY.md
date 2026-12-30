# Security policy

This community integration is read-only. It is not affiliated with SMA or
Home Assistant. Users should run the latest supported release and keep Home
Assistant and their wallbox firmware updated.

Please do not report exploitable vulnerabilities, access credentials, bearer
tokens, complete Home Assistant configuration backups, or private network
information in public issues. Use GitHub's private vulnerability reporting
feature in this repository once it is enabled. If it is not available, request
a private reporting channel from the maintainer without disclosing details.

The integration uses the Home Assistant-managed HTTPS session and a fixed
allowlist of three routes on the configured wallbox. An explicitly confirmed
SHA-256 certificate pin verifies the peer before login; no application traffic
is sent during untrusted-certificate discovery. A configured pin authenticates
the certificate independently of public CA, hostname, or expiry checks.
Verify the fingerprint against a trusted reference before approval. A changed
pin requires a consciously approved new certificate. Users should protect the
Home Assistant administrator account, configuration directory and backups.

The user's local Home Assistant config entry holds credentials; this is not
an encrypted credential vault. The integration does not expose a service or
write controls. It relies on Home Assistant's security and network boundary.
No runtime Python packages beyond the Home Assistant environment are declared.

Reproduce the offline tests using:
```sh
python3 -m unittest discover -s tests -v
python3 tests/audit_security.py
```

Tests do not certify the firmware or guarantee the absence of vulnerabilities.
