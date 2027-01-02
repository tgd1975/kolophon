# 0019: Dauerbetrieb am eigenen Rechner mit Benutzerdiensten aus eigener Programmkopie

**Status:** vorgeschlagen

## Ausgangslage

Phase 1 läuft am eigenen Rechner ([0014](0014-zuerst-lokal-dann-cloud.md)). Umgebung und Server wurden bisher von Hand
gestartet, meist aus einem Chat, und der Server endete mit ihm. Das System soll ohne Chat laufen. Im selben
Arbeitsordner wird gleichzeitig entwickelt: Zweige wechseln, halbfertige Änderungen liegen herum.

## Entscheidung

- Dienste von systemd im eigenen Benutzerkonto, ohne sudo. Sie starten nach dem Anmelden und kommen nach einem
  Absturz wieder, mit wachsendem Abstand, ohne je aufzugeben.
- Sie laufen aus einer **eigenen Programmkopie** eines festen Commits von `origin/main` außerhalb des Arbeitsordners,
  mit fertigen Python-Umgebungen. Der vorige Stand bleibt liegen. Ein neuer Stand kommt nur auf Befehl.
- Die Daten bleiben unter `data/` im Haupt-Ordner, die Zugangsdaten unter `~/.config/kolophon/`.
- Die Dienste starten die Programme direkt aus den `.venv`-Ordnern, nicht über `uv run`.
- Verwaltet wird alles mit `kolophon-betrieb` aus [`betrieb/`](../../betrieb/README.md). Steht eine Migration an,
  wechselt es den Stand nicht.

## Verworfen

- **Direkt aus dem Arbeitsordner starten:** am einfachsten, aber jeder Zweigwechsel änderte den laufenden Betrieb mit
  dem echten Bestand.
- **`uv run` im Dienst:** `uv` ist als Snap installiert. Seine Prozesse wandern in eine eigene Gruppe, systemd verlöre
  sie beim Beenden und Überwachen.
- **Container für Server und Pipeline:** ein weiteres Bauwerk samt Netz zu Spark und Dateirechten, ohne Gewinn für
  einen Rechner.
- **Systemdienste:** bräuchten sudo und liefen vor dem Anmelden, was niemand braucht.

## Folgen

- Ein Merge auf `main` wirkt erst nach `kolophon-betrieb aktualisieren`.
- Je Stand liegt eine eigene Kopie samt Umgebungen unter `~/.local/share/kolophon/`, zwei Stände zugleich.
- Wer abgemeldet ist, hat keinen Server.
- Neben dem Dienst darf die Umgebung `echt` nicht von Hand gestartet oder gestoppt werden.
- Ein hängendes Spark mit offenem Port bleibt unbemerkt.
- `betrieb/` gilt nur für Phase 1. In Databricks übernimmt die Plattform den Betrieb.
