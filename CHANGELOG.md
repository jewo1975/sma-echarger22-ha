# Changelog

## 0.3.1 – Initial public release
- Hardened host/credential/interval validation, fixed request bodies and authorization, duplicate JSON and measurement rejection, bounded token reuse.
- Additional regression tests (39 functional tests and 19 offline security cases).
- Independent integration icon and explicit grid sensor icons, Marketplace metadata, MIT license, English and German README, security policy and GitHub validation workflows.
- All 48 existing entities retain their IDs. Maintainer hardware smoke test and GitHub Marketplace, Hassfest and offline test workflows passed. Catalog acceptance is still pending.

## 0.3.0 – Testversion
- Neun Sensoren für den Netzanschlusspunkt, gruppiert als separates Gerät.
- Sieben direkt beobachtete Messwerte und zwei abgeleitete positive Netzbezugs-/Einspeiseleistungen.
- Feste, optionale GET-Abfrage an den beobachteten Dashboard-Endpunkt. Gleiche lokale Anmeldung und TLS-Prüfung; keine Schreibbefehle.
- Strenge Gruppen-, Messwert- und Einheitenprüfung, keine erfundenen Nullwerte bei fehlenden Daten.
- 30 Funktions-/Flowtests und 19 Offline-Sicherheitstests bestanden. Praxistest dieser Version unter HAOS wurde erfolgreich durchgeführt.

## 0.2.3 – Testversion
- Anzeigename: SMA eCharger 22, weiterhin ausschließlich lesender Zugriff.
- Automatische Zertifikatsbestätigung bei jeder bewussten Einrichtung, Neukonfiguration und Reauth; kein zusätzlicher Schalter. Bestehende Pins bleiben beim normalen Neustart erhalten.
- Sechs signierte Rohwertsensoren als Diagnose; drei nichtnegative Ladeleistungssensoren pro Phase. Bestehende IDs und Rohwertsemantik bleiben unverändert. Insgesamt 39 Entitäten.
- Sicherheitskorrekturen: begrenzte unkomprimierte API-Antworten, Kanal- und Werteprüfung, sichere Tokenvalidierung, Diagnose-Whitelist, robuste JSON-Fehlerbehandlung.
- 26 automatisierte Funktions- und 19 Offline-Sicherheitstests; reale HAOS-Prüfung dieser Version steht noch aus.

## 0.2.2 – Testversion
- Expliziter Schalter „Zertifikat automatisch neu erkennen“ bei Neukonfiguration und Reauth.
- Ignoriert einen vom Frontend wieder eingesetzten bzw. vorhandenen Fingerabdruck nur bei bewusst aktivierter Option, verlangt anschließend ausdrückliche Bestätigung des neu ermittelten Pins.
- Zwei zusätzliche Regressionstests prüfen das Überschreiben des alten Formular-Standardwertes und die Erkennung bei einem regulär vertrauenswürdigen Zertifikat.
- Bestehende Geräte, Sensoren und Binärsensoren unverändert.

## 0.2.1 – Testversion
- Automatische TLS-Zertifikaterkennung bei leerem Fingerabdruck.
- Reguläre CA-/Hostnamenprüfung wird bevorzugt; wenn sie scheitert, ist eine ausdrückliche Bestätigung des zuvor verglichenen Zertifikat-Fingerabdrucks nötig.
- Keine Übertragung von Zugangsdaten vor der Zertifikatbestätigung; spätere Abweichungen werden weiterhin blockiert.
- Erneutes Erkennen über „Neu konfigurieren“, ohne bestehende Entitäten zu löschen.
- Zusätzliche automatisierte TLS- und Config-Flow-Tests.
- Bestehende 36 Entitäten und Config-Einträge unverändert.

## 0.2.0 – Testversion
- Klartext-Ladestatus (drei auf realer Hardware bestätigte Zustände).
- Binärsensoren für Fahrzeugverbindung und aktiven Ladevorgang.
- Anzahl aktiver Ladephasen und berechneter Leistungsfaktor.
- Drei positive Ladestromsensoren; Rohwert-Sensoren und deren Historie unverändert.
- Klartext für bekannte allgemeine SMA-Diagnosecodes.
- Übersetzungen Deutsch/Englisch, Testfälle und Upgrade-Anleitung.

## 0.1.0 – Testversion
- 25 Rohwert-/Messsensoren aus der lokalen HTTPS-API.
- Benutzeranmeldung, Tokenverwaltung, Zertifikat-Pinning, Einrichtung in HA.
