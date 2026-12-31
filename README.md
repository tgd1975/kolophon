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
- [Entscheidungen](docs/entscheidungen/): eine Datei je Architekturentscheidung

## Nächste Schritte

1. Prüfen, ob der Databricks-Zugang Mistral und die Buchkataloge erreicht.
2. Pilot mit zehn Regalböden und normaler Kamera.
3. Anhand der Trefferquote je Sprache entscheiden, ob gebaut wird.

## Was nicht hierher gehört

Fotos, Bestandsdaten, Zugangsdaten und Angaben zum eigenen Netzwerk.

Git-Hooks blockieren Fotos, Bestandsdaten und erkennbare Zugangsdaten vor Commit und Push. Nach dem Klonen einmal einschalten (Python 3 nötig):

```bash
git config core.hooksPath .githooks
```

## Lizenz

Noch nicht festgelegt.
