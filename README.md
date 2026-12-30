# Kolophon

Kolophon macht aus Fotos von Bücherregalen eine durchsuchbare Bibliothek: Buchrücken erkennen, Ausgabe bestimmen, anreichern, verkaufen oder behalten.

Der Kolophon ist der Schlussvermerk alter Bücher mit Drucker, Ort und Jahr.

> **Stand:** Konzept. Es gibt noch keinen lauffähigen Code.

## Bestandteile

| Baustein | Aufgabe |
| --- | --- |
| Erfassungs-App (Android) | ganze Kästen, Regalböden und einzelne Bücher aufnehmen, prüfen, verkaufen |
| Bibliotheks-App (Android) | Katalog, Regalansicht mit gescannten Buchrücken, Leseliste, einfacher Buch-Scan |
| Pipeline (Databricks) | Rohdaten, Buchbestimmung, Anreicherung, Kennzahlen |
| Synology-Plugin | natives DSM-Paket ohne Container, hält die Bibliothek lokal und holt Änderungen in Intervallen |

Beide Apps sprechen dieselbe API.

## Geplanter Aufbau

Ordner entstehen erst, wenn sie Inhalt haben.

```
contracts/    API, Ereignisse, Schemas
core/         Fachlogik und ihre Tests
pipeline/     Jobs, SQL, Dashboards, Bundle
server/       API der Databricks App, Datenbankmigrationen
synology/     DSM-Paket (Go, SQLite)
apps/         Android: erfassung, bibliothek, gemeinsam
prompts/      je Aufgabe eine Datei mit Version
config/       Schwellenwerte, Verkaufsregeln, Kataloge
evals/        Auswertung der KI, ohne Fotos
docs/         Konzept, Architektur, Entscheidungen
```

## Dokumentation

- [Konzept](docs/konzept.md): was das System tut
- [Architektur und Engineering](docs/architektur.md): wie es gebaut, getestet und betrieben wird
- [Umsetzungsplan](docs/umsetzungsplan.md): Arbeitspakete, Abnahme und Reihenfolge
- [Entscheidungen](docs/entscheidungen/): eine Datei je Architekturentscheidung

## Nächste Schritte

1. MVP nach dem [Umsetzungsplan](docs/umsetzungsplan.md): Fotos rein, Inventarliste und Verkaufsweg raus.
2. Danach Apps, Server und Bibliothek, gegen künstliche Daten.
3. Zugriffstest und Pilot mit zehn Regalböden, sobald Zugänge und Fotos da sind.
4. Anpassen, was sich dabei zeigt.

## Was nicht hierher gehört

Fotos, Bestandsdaten, Zugangsdaten und Angaben zum eigenen Netzwerk.

## Lizenz

[MIT](LICENSE)
