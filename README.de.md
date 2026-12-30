# SMA eCharger 22 – Version 0.3.1

Lokale Home-Assistant-Custom-Integration für den SMA eCharger EVC22-3AC-20, entwickelt anhand der bestätigten HTTPS-API-Abfragen mit Firmware 2.7.31.R. Keine Cloud, keine Modbus-Register und keine Steuerbefehle.

**Mit KI erstellt, durch den Betreiber an realer Hardware geprüft.** Unabhängiges Community-Projekt von [jewo1975](https://github.com/jewo1975); keine offizielle SMA- oder Home-Assistant-Integration. MIT-Lizenz.
 
## Installation über den Marketplace
Öffne Einstellungen → Marketplace → Aus Link hinzufügen und verwende die Repository-Adresse `https://github.com/jewo1975/sma-echarger22-ha`. Bei einem noch nicht im Katalog gelisteten Repository muss ein GitHub-Konto mit dem Marketplace verbunden sein. Die Kategorie lautet Integration. Nach Installation: Einstellungen → Geräte & Dienste → Integration hinzufügen → SMA eCharger 22.

Unterstützte Basisversion für die erste Veröffentlichung: Home Assistant 2026.12.0 oder neuer. Ältere Versionen sind nicht geprüft.

## Installation auf HAOS (manuell)
1. Ein Home-Assistant-Backup anlegen.
2. ZIP entpacken. Den enthaltenen Ordner `custom_components/sma_echarger22/` vollständig in das HA-Konfigurationsverzeichnis kopieren, neben `configuration.yaml`:
   `/config/custom_components/sma_echarger22/manifest.json` muss anschließend existieren.
   Bei Zugriff über Samba oder den File Editor kann das Konfigurationsverzeichnis auch als `homeassistant` bezeichnet werden.
3. Home Assistant neu starten.
4. Einstellungen > Geräte & Dienste > Integration hinzufügen > **SMA eCharger 22**.
5. IP-Adresse oder Hostname der Wallbox, SMA-Benutzername und SMA-Passwort eingeben. Standardintervall: 10 s.
6. Das Zertifikat wird automatisch ermittelt. Den angezeigten SHA-256-Fingerabdruck mit einer vertrauenswürdigen Referenz vergleichen und ausdrücklich bestätigen. Erst danach werden die Zugangsdaten gesendet und die Leseberechtigung geprüft. 46 Sensoren und 2 Binärsensoren erscheinen unter zwei Geräten: der Wallbox und dem Netzanschlusspunkt.

Keine Passwörter oder Zugriffstoken sind im Paket enthalten. HA speichert die Anmeldedaten im lokalen Konfigurationseintrag; schütze die HA-Backups und den Zugriff auf das Konfigurationsverzeichnis. Benutze möglichst ein SMA-Benutzerkonto mit eingeschränkten Rechten, soweit die Wallbox den Live-Lesezugriff gestattet.

## Update auf 0.3.1
Die bestehende Integration **nicht entfernen und nicht neu hinzufügen**. Das neue ZIP in das HA-Konfigurationsverzeichnis laden und die alten Komponenten-Dateien überschreiben:
```bash
unzip -o /config/SMA_eCharger22_v0.3.1_Marketplace.zip "custom_components/sma_echarger22/*" -d /config/
ha core check
```
Erst nach erfolgreichem Check: `ha core restart`. Die vorhandenen Entitäten behalten ihre Unique IDs und Messwert-Semantik; Zugangsdaten und bereits bestätigte Fingerabdrücke bleiben im Konfigurationseintrag. Die sechs signierten Phasenstrom-/Wirkleistung-Rohwerte werden der Diagnose zugeordnet (ggf. aktualisiert HA die Anzeigenamen erst nach dem Neustart). Bei einem Update von 0.2.2 oder älter werden zusätzlich die drei Ladeleistungsentitäten aus 0.2.3 angelegt. 0.3.0 ergänzt neun Sensoren unter einem separaten Gerät „SMA Netzanschlusspunkt“.

## Sichere Zertifikatsprüfung
- Bei jeder neuen Einrichtung, manuellen Neukonfiguration und erneuten Anmeldung wird das TLS-Zertifikat automatisch ermittelt und ausdrücklich zur Bestätigung vorgelegt. Es gibt keinen zusätzlichen Schalter und kein manuelles Fingerabdruckfeld.
- Bei der Erkennung findet nur ein TLS-Handshake statt: Es werden keine Anmeldedaten oder HTTP-Anfragen übertragen.
- Den angezeigten SHA-256-Fingerabdruck vollständig mit einer vertrauenswürdigen Referenz vergleichen, etwa mit dem Zertifikat der bereits bekannten Wallbox in Firefox (Schlosssymbol → Verbindungsinformationen → Zertifikat anzeigen). Bei abweichendem bisher gespeichertem Fingerabdruck die Ursache klären, bevor man das neue Zertifikat bestätigt.
- Erst nach Bestätigung versucht die Integrations-Einrichtung die Anmeldung mit den eingegebenen Zugangsdaten. Auch dabei wird exakt der bestätigte Fingerabdruck geprüft. Ab dann bleibt er im lokalen HA-Konfigurationseintrag gespeichert; ein späterer Zertifikatswechsel wird nicht unbemerkt akzeptiert.
- Ein erstmalig erkanntes Zertifikat ohne unabhängigen Vergleich ist nicht automatisch authentisch. Es gibt keine Option zum vollständigen Abschalten der Serveridentitätsprüfung.
- Bereits gespeicherte Zertifikat-Fingerabdrücke funktionieren nach einem normalen HA-Neustart unverändert und benötigen keine erneute Bestätigung. Bei Zertifikatswechsel Geräte & Dienste → SMA eCharger 22 → Drei-Punkte-Menü → Neu konfigurieren öffnen und den neuen Fingerabdruck erst nach der Prüfung bestätigen.
- Kein globaler CA-Import, kein Eingriff in die Wallbox-Firmware, kein Modbus und kein dauerhaft ungesichertes TLS.

## Sensoren
Ladeleistung, kumulierte Ladeenergie, Energie des Ladevorgangs, Ladestatus-Code; Strom, Spannung, Wirk-, Schein- und Blindleistung je Phase; Schein- und Blindleistung insgesamt; Status- und Ereigniscodes. Die kumulierte Ladeenergie nutzt kWh und total_increasing für das Energie-Dashboard.

- `Measurement.Metering.GridMs.TotWIn.ChaSta` → W. Beim realen dreiphasigen Laden mit 10,7035 kW bestätigt; Summe der drei Phasen entsprach der Gesamtladeleistung.
- `Measurement.Metering.GridMs.TotWhIn.ChaSta` → Wh, geteilt durch 1000 → kWh.
- `Measurement.ChaSess.WhIn` → Wh, geteilt durch 1000 → kWh. Der Wert blieb bei Ladepause erhalten und wurde beim Abstecken auf 0 zurückgesetzt.
- Beobachtete Ladestatuscodes: 200111 = nicht verbunden; 200112 = verbunden, lädt nicht; 200113 = lädt. Die enum-Sensoren verwenden sprachunabhängige Zustände (`disconnected`, `connected_idle`, `charging`) und übersetzen diese in der UI. Weitere Codes werden nicht geraten: Textstatus `unknown_code`, abhängige Binärsensoren unbekannt.
- Ladestrom L1/L2/L3: positiver Betrag des jeweiligen Phasenstroms, bei bestätigtem Ladezustand „nicht lädt“ 0 A; ursprüngliche signierte Stromsensoren bleiben mit identischen IDs und Werten als Diagnoseentitäten erhalten.
- Ladeleistung L1/L2/L3: jeweilige nichtnegative Wirkleistung bei bestätigtem Ladevorgang, 0 W im bestätigten Standby. Negative Messwerte bleiben in den ursprünglichen Wirkleistungssensoren (Diagnose) erhalten; sie werden nicht als positive Ladeenergie interpretiert. Unbekannte oder fehlende Werte bleiben unbekannt.
- Aktive Ladephasen: Anzahl der Phasen mit mindestens 1 A während des bestätigten Ladevorgangs. Die Schwelle ist eine Heuristik zur Trennung von Standby und Ladung. Bei fehlenden Phasenwerten während der Ladung bleibt der Sensor unbekannt.
- Leistungsfaktor: Gesamtladeleistung (W) / Gesamtscheinleistung (VA), nur während bestätigter Ladung und bei plausiblen Zahlen. Kleine Rundungsabweichungen werden auf maximal 1 begrenzt; im Standby ist der Wert unbekannt.
- Diagnose-Klartext: allgemeine SMA-Codes 307 (OK; auf diesem Gerät bestätigt), 455 (Warnung), 35 (Fehler). Weitere Codes erhalten `unknown_code`; die originalen Codes bleiben immer verfügbar.
- Fehlende/NaN-Werte bleiben unbekannt; eine unterbrochene Verbindung wird als nicht verfügbar angezeigt.
- Historische API-Abfragen, Ladeunterbrechungszähler, Ladezeiten, PV-Anteile und BYD-SOC sind für spätere Versionen vorgesehen.

## Netzanschlusspunkt (neu in 0.3.0)

Die Weboberfläche des getesteten eChargers liefert die Messwerte für `Plant:1` am Netzanschlusspunkt über `GET /api/v1/widgets/gridconnection?componentId=Plant:1`. Das sind Daten der Anlagenbilanz (bei der getesteten Installation mit Sunny Home Manager 2.0), nicht die Ladeleistung oder die PV-Produktion. Ein separates Gerät in HA verhindert die Verwechslung mit den Wallbox-Messwerten. Die Werte werden mit derselben lokalen Anmeldung und Zertifikatprüfung gelesen; die zusätzliche Abfrage ist optional. Bei fehlender Unterstützung, fehlender Berechtigung, fehlerhafter Antwort oder Verbindungsfehler bleiben die Netzsensoren unbekannt/nicht verfügbar, während die Wallbox-Werte weiter aktualisiert werden. Ein Zertifikatfehler blockiert weiterhin die Aktualisierung.

Beobachtete Felder aus dem Dashboard, ohne Skalierung:

| Gruppe | labelTagId | unitTagId | Sensor |
|---|---:|---:|---|
| 2113 | 3049 | 18 | Anlagenwirkleistung (W) |
| 2113 | 3050 | 16 | Anlagenblindleistung (var) |
| 2113 | 254 | 7 | Netzfrequenz (Hz) |
| 2113 | 1401 | 302 | Verschiebungsfaktor (dimensionslos) |
| 40333 | 325 | 14 | Netzspannung L1 (V) |
| 40333 | 327 | 14 | Netzspannung L2 (V) |
| 40333 | 329 | 14 | Netzspannung L3 (V) |

Bestätigte Vorzeichenkonvention: negative Anlagenwirkleistung = Netzbezug, positive = Netzeinspeisung. Zwei abgeleitete Leistungssensoren zeigen den Bezug als `max(0, -W)` und die Einspeisung als `max(0, W)`. Fehlende Rohleistung ergibt niemals eine erfundene Null. Der Verschiebungsfaktor ist nicht die gleiche Größe wie der bisherige Leistungsfaktor der Wallbox. Die Netzleistungswerte sind **W**, keine aufsummierte Energie in kWh. Wer den Netzbezug bereits über eine Home-Manager-Integration erfasst, sollte ihn nicht doppelt im Energie-Dashboard berücksichtigen.

## Technische Grenzen / Sicherheit
Die Integration verwendet nur HTTPS-POST an `/api/v1/token` (Anmeldung) und `/api/v1/measurements/live/` (lesende Messwertabfrage) sowie HTTPS-GET an `/api/v1/widgets/gridconnection?componentId=Plant:1` (optionale lesende Abfrage des Netzanschlusspunktes, feste Query). Kein Zugriff auf Schreib-/Parameter-/Steuerendpunkte; keine Schalter, Buttons oder Dienste, die die Wallbox verändern. Keine Weiterleitung von Zugangsdaten bei HTTP-Redirects; kein Internet-Portforwarding nötig. Nach Ablauf des Tokens oder HTTP 401 wird neu angemeldet. Wenn keine Gültigkeitsdauer angegeben wurde, wird der Token höchstens etwa eine Stunde wiederverwendet; bekannte Laufzeiten sind maximal auf einen Tag begrenzt. Bei ungültigen Zugangsdaten steht die Home-Assistant-Neuanmeldung zur Verfügung. Ein einheitlicher DataUpdateCoordinator vermeidet eine separate Anfrage je Sensor.

API-Antworten sind auf 64 KiB (Anmeldung und Netzanschlusspunkt) bzw. 512 KiB (Wallbox-Messungen) beschränkt. Es werden unkomprimierte Antworten angefordert; unerwartete Kompression wird abgelehnt. Nur bekannte Messkanäle und Werte innerhalb großzügiger gerätespezifischer Plausibilitätsgrenzen werden akzeptiert. Unbekannte Kanalnamen werden nicht in Diagnoseexporten ausgegeben. Kontrollzeichen und überlange Zugriffstoken werden vor ihrer Verwendung abgewiesen. Die Plausibilitätsgrenzen sind defensive Annahmen, keine vom Hersteller verifizierten Messgrenzen.

Versionen bis 0.2.2 wurden mit einem realen SMA eCharger EVC22-3AC-20 unter HAOS getestet. Standby, dreiphasiges Laden, Ladepause, Abstecken und die Zertifikatbestätigung wurden beobachtet. 0.3.0 wurde auf realer HAOS-Hardware mit 48 Entitäten, Zertifikatbestätigung und allen neun Netzanschlusspunkt-Sensoren erfolgreich geprüft. 0.3.1 enthält zusätzliche Schutzmaßnahmen und ein eigenes Icon. 39 automatisierte Funktions-/Flowtests und 19 separate Offline-Sicherheitstests gegen lokale TLS-Mocks wurden bestanden. HA-Schnittstellen wurden teilweise simuliert. Die offiziellen Marketplace- und Hassfest-Prüfungen sowie die Testmatrix mit Python 3.12, 3.13 und 3.14 waren erfolgreich. Der Betreiber bestätigte für 0.3.1 einen erfolgreichen Praxistest mit einphasiger Überschussladung, Netzpunktmesswerten und Statusänderungen ohne beobachtete neue Fehler. Keine vollständige Sicherheitszertifizierung. Die Abfrage benutzt ausschließlich den vom Administrator konfigurierten Host; es wird kein separates privates Adressnetz erzwungen. Bei IPv6 werden seit 0.3.1 keine Scope-/Zonen-IDs unterstützt. Zwei-Phasen-Ladung wurde bislang nur simuliert. 

Mit KI erstellt; unabhängig von SMA und Home Assistant.

## Deinstallation
Integration unter Geräte & Dienste entfernen, `/config/custom_components/sma_echarger22` löschen und HA neu starten. Andere Integrationen bleiben unverändert.

## Tests (optional, für Entwicklung)
Mit Python 3.12+, aiohttp und openssl: `python3 -m unittest discover -s tests -v`. Sicherheitstests: `python3 tests/audit_security.py`.
