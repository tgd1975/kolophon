# Kolophon

Kolophon macht aus Fotos von Bücherregalen eine durchsuchbare Bibliothek: Buchrücken erkennen, Ausgabe bestimmen, anreichern, verkaufen oder behalten.

Der Kolophon ist der Schlussvermerk alter Bücher mit Drucker, Ort und Jahr.

> **Stand:** Umsetzung der ersten Phase. Lauffähig sind bisher die [lokale Umgebung](lokal/README.md), die Fachlogik in `core/`, die [API](server/README.md), die [Pipeline](pipeline/README.md) bis Gold Verkauf, das [Werkzeug für den Pilot](pilot/README.md), [Export und Import](sicherung/README.md), der [digitale Zwilling](zwilling/README.md) je Buch, der [Serien-Scan mit der Webcam](serienscan/README.md), der [Dauerbetrieb am eigenen Rechner](betrieb/README.md) und eine erste Version der [Erfassungs-App](apps/README.md), jeweils mit Tests; die Bibliotheks-App gibt es noch nicht.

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
lokal/        lokale Umgebung für Phase 1
pilot/        Werkzeug für den Pilot
zwilling/     Digitaler Zwilling: Geschichte je Buch, Trainingsdaten
sicherung/    Export und Import einer Sammlung
serienscan/   Bücher mit der Webcam nacheinander scannen
betrieb/      Dauerbetrieb am eigenen Rechner: Umgebung und Server als Dienste
gestell/      Scan-Karton für die Webcam: Druckteile, Licht, Anleitung
apps/         Android: erfassung, bibliothek, gemeinsam
prompts/      je Aufgabe eine Datei mit Version
config/       Schwellenwerte, Verkaufsregeln, Kataloge
evals/        Auswertung der KI, ohne Fotos
docs/         Konzept, Architektur, Entscheidungen
```

## Dokumentation

- [Konzept](docs/konzept.md): was das System tut
- [Funktionstest](docs/funktionstest.md): wann Phase 1 fertig ist und wie man es prüft
- [Architektur und Engineering](docs/architektur.md): wie es gebaut, getestet und betrieben wird
- [Entscheidungen](docs/entscheidungen/): eine Datei je Architekturentscheidung

## Nächste Schritte

Das MVP entsteht in zwei Phasen: zuerst lokal, so nah wie möglich an Databricks, nach dem Funktionstest in der Cloud.

1. Vorab prüfen, ob der Databricks-Zugang Mistral und die Buchkataloge erreicht.
2. Phase 1: lokale Umgebung, dann der Pilot mit zehn Regalböden und normaler Kamera.
3. Anhand der Trefferquote je Sprache entscheiden, ob Erfassungs-App und Verkauf gebaut werden.
4. Phase 2: Übertragung nach Databricks.

## Was nicht hierher gehört

Fotos, Bestandsdaten, Zugangsdaten und Angaben zum eigenen Netzwerk.

Git-Hooks blockieren Fotos, Bestandsdaten und erkennbare Zugangsdaten vor Commit und Push. Nach dem Klonen einmal einschalten (Python 3 nötig):

```bash
git config core.hooksPath .githooks
```

## Lizenz

Noch nicht festgelegt.
