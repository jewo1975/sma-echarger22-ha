# Sicherheitsprüfung / Security review – SMA eCharger 22 v0.3.1

**Stand:** 30. Dezember 2026  
**Prüfgegenstand:** Community-Integration für Home Assistant, Versionen 0.3.0 und 0.3.1.  
**Verfahren:** Quellcode-Review, automatisierte Funktions- und Negativtests in einer isolierten lokalen Umgebung mit simulierten HTTPS-Servern und Home-Assistant-Schnittstellen. KI-gestützte Entwicklungsprüfung, kein unabhängiges Sicherheitszertifikat.

## Ergebnis

| Prüfung | v0.3.0 | v0.3.1 |
|---|---:|---:|
| Funktion, Datenverarbeitung, Konfiguration und TLS | 30/30 | 39/39 |
| Gesonderte Security-Regressionstests | 19/19 | 19/19 |
| Summe | 49/49 | 58/58 |

Die Tests liefen lokal erfolgreich. Im getesteten Umfang wurden keine verbleibenden kritischen Sicherheitsprobleme festgestellt. Die zusätzliche Codeprüfung ergab Härtungsmöglichkeiten, die in 0.3.1 umgesetzt und erneut getestet wurden.

## Prüfumfang und Ergebnisse

| Bereich | Ergebnis |
|---|---|
| HTTPS, Zertifikatsprüfung | Vertrauen vor Anmeldung; falscher Fingerabdruck bzw. unbekannte CA ohne Pin führen zu keiner Übertragung der Zugangsdaten. |
| Zertifikatswechsel | Bestätigung bei manueller Neukonfiguration und erneuter Authentifizierung; Ablehnung oder Wechsel vor Login blockiert den Zugriff. |
| HTTP-Weiterleitungen | Bei Anmeldung und Messwertabfrage gesperrt; das Weiterleitungsziel erhält keine Anfrage. |
| Schreibzugriffe | Nur drei ausdrücklich erlaubte Routen: Anmeldung, lokale Live-Messwerte und Netzanschluss-Widget. Keine Steuerungsdienste oder verändernden Gerätebefehle. |
| Host und Eingaben | Striktere Validierung von Hostname/IP-Adresse, Fingerabdruck, Zugangsdaten und Abfrageintervall. Keine mehrdeutigen numerischen IP-Formate oder URL-Injektion. |
| Token | Ungültige, überlange und manipulierte Token abgelehnt; begrenzte Lebensdauer, bei HTTP 401 maximal ein erneuter Anmeldeversuch. |
| JSON und Messwerte | Größenlimits, keine komprimierten Antworten, begrenzte bekannte Messkanäle, Einheiten- und Zahlenvalidierung; doppelte JSON-Schlüssel abgelehnt, mehrdeutige Messzeilen nicht übernommen. |
| Fehlermeldungen/Diagnose | Testdaten mit Passwörtern und Token in fehlerhaften Serverantworten werden nicht unkontrolliert ausgegeben. Diagnose enthält bekannte Kanalnamen und Update-Metadaten, keine Messwerte oder Anmeldedaten. |
| Ausfall der optionalen Netzpunkt-Abfrage | Wallbox-Messwerte bleiben bei gewöhnlichen Fehlern verfügbar; bei TLS-Identitätsfehler wird nicht unsicher weitergearbeitet. |
| Abhängigkeiten | Keine zusätzlichen Laufzeitpakete im Manifest; die Integration verwendet die Home-Assistant-Umgebung. |

## Grenzen und Voraussetzungen

- 0.3.0 wurde vom Betreiber auf realer SMA eCharger 22 (EVC22-3AC-20) in Home Assistant mit 48 Entitäten getestet. Der Betreiber berichtete anschließend einen erfolgreichen Praxistest der gehärteten 0.3.1 mit einphasiger Überschussladung, Netzpunktmesswerten, Diagnose und Statusupdates ohne beobachtete neue Fehler. Andere Firmwarestände und Anlagen sind nicht bestätigt.
- Die realen Zugangsdaten, das lokale Netzwerk und die Firmware wurden nicht angegriffen oder geprüft. Die automatisierten Tests verwenden synthetische Zugangsdaten und temporäre Testzertifikate.
- Das Zertifikatspinning authentifiziert das konkret bestätigte Zertifikat unabhängig von öffentlicher CA, Hostnamen- und Ablaufprüfung. Beim ersten Vertrauen muss der Fingerabdruck über eine bereits vertrauenswürdige Referenz unabhängig geprüft werden. Keine automatische Annahme eines abweichenden Pins.
- Home Assistant speichert die Zugangsdaten in seinen Konfigurationseinträgen; sie können auch in Backups enthalten sein. Dies ist kein separat verschlüsselter Passworttresor. Administratorzugang und Backups müssen geschützt sein.
- Die Hostwahl ist eine Administratorentscheidung. Es wird keine generelle Beschränkung auf private IP-Netze erzwungen; lokale Adressen sind vorgesehen. IPv6 mit Scope-ID wird nicht unterstützt.
- Ein dedizierter CVE-Abgleich aller HA-Abhängigkeiten sowie Bandit/Ruff und echte HA-Testumgebung waren lokal nicht verfügbar. Kein unabhängiger Penetrationstest oder Nachweis vollständiger Fehlerfreiheit.
- Die offiziellen Marketplace- und Hassfest-Prüfungen sowie sämtliche Offline-Tests auf Python 3.12, 3.13 und 3.14 wurden für den unveränderten Integrationscode auf GitHub erfolgreich ausgeführt. Siehe [GitHub Actions](https://github.com/jewo1975/sma-echarger22-ha/actions).

## Wiederholung

```sh
python3 -m pip install "aiohttp>=3.14,<4"
python3 -m unittest discover -s tests -v
python3 tests/audit_security.py
```

OpenSSL muss für die lokalen TLS-Tests installiert sein.

**Freigabeempfehlung:** v0.3.1 als erste öffentliche Community-Version bereitstellen; die Katalogaufnahme bedarf noch der Prüfung und Genehmigung durch das Marketplace-Team. Sicherheitsprobleme privat gemäß SECURITY.md melden.

---

**English summary:** 58 local tests passed for v0.3.1 (39 functional/configuration tests, 19 dedicated security regression cases). No remaining critical issue was found within the tested scope. The tests use simulated HTTPS servers and HA interfaces. The maintainer reported a successful real-hardware smoke test of 0.3.1, and official GitHub checks passed. Independent security/dependency audits remain pending. Certificate pinning, credential storage, and first-use verification limitations are described above. This is not a security certification or firmware penetration test.
