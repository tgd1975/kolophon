# Kolophon

Pipeline und zwei Android-Apps, die aus Regalfotos eine Bibliothek machen. Details: `docs/konzept.md` und `docs/architektur.md`.

Stand: Phase 1 (lokal) ist gebaut. Es fehlen der Test mit echtem Handy und Regal und die Auswertung des Pilots, siehe `TODO.md`. Build- und Testbefehle hier eintragen, sobald es sie gibt. Keine Befehle erfinden.

## Befehle

- Schutz-Hooks testen: `python3 -m unittest discover -s .githooks`
- Vertrag testen (Schemas, Beispiele, OpenAPI): `uv run --directory contracts pytest 2>&1 | cat`
- Fachlogik testen: `uv run --directory core pytest 2>&1 | cat`
- Pipeline testen, ohne Dienste: `uv run --directory pipeline pytest 2>&1 | cat`
- Pipeline gegen die lokale Testumgebung: `uv run --directory pipeline pytest -m dienste 2>&1 | cat` – rund 15 Minuten
- Pilot-Werkzeug testen: `uv run --directory pilot pytest 2>&1 | cat` (ohne Dienste); mit `-m dienste` gegen die lokale Testumgebung, rund 3 Minuten
- Digitalen Zwilling testen: `uv run --directory zwilling pytest 2>&1 | cat` (ohne Dienste); mit `-m dienste` gegen die lokale Testumgebung, einige Minuten
- Digitalen Zwilling ansehen oder Trainingsdaten ausgeben: `uv run --project zwilling kolophon-zwilling ansehen --sammlung <kennung>` (auch `trainingsdaten`) – `zwilling/README.md`; die Ausgabe zeigt den Bestand, nie veröffentlichen
- Serien-Scan testen: `uv run --directory serienscan pytest 2>&1 | cat` (ohne Kamera, Netz und Dienste)
- Serien-Scan starten (Geräteschlüssel davor, `serienscan/README.md`): `uv run --project serienscan kolophon-serienscan`
- Serien-Scan auswerten (Zeit vom Auflegen bis zum Erkennen, Gründe): `uv run --project serienscan kolophon-serienscan --auswertung` – die Ausgabe enthält ISBN aus dem Bestand, nie veröffentlichen
- Server testen: `uv run --directory server pytest 2>&1 | cat` (ohne Dienste); mit `-m dienste` gegen PostgreSQL und Spark, einige Minuten
- Server starten (Schritte davor in `server/README.md`): `uv run --project server kolophon-server start --anmeldung geraeteschluessel`
- Dauerbetrieb testen: `uv run --directory betrieb pytest 2>&1 | cat` (ohne systemd, Docker und uv); mit `-m dienste` echte Dienste in eigener Umgebung, rund 10 Minuten, die Testumgebung muss gestoppt sein
- Dauerbetrieb (einrichten, Stand wechseln, Zustand): `uv run --project betrieb kolophon-betrieb status` – `betrieb/README.md`
- Sicherung testen: `uv run --directory sicherung pytest 2>&1 | cat` (ohne Dienste); mit `-m dienste` rund 10 Minuten, die Testumgebung muss gestoppt sein
- Scan-Karton (`gestell/`) neu erzeugen: Befehl in `gestell/README.md`; Druckprojekt zur Probe slicen: `uv run --script gestell/druckprojekt.py --slicen 2>&1 | cat`
- Erfassungs-App testen, in `apps/`: `./gradlew :gemeinsam:api:test :gemeinsam:kamera:testDebugUnitTest :erfassung:testDebugUnitTest`
- Erfassungs-App bauen und Lint, in `apps/`: `./gradlew :erfassung:assembleDebug :erfassung:lintDebug`

Lokale Umgebung (`lokal/`, braucht Java 17 und Docker, Einzelheiten in `lokal/README.md`):

- `uv run --project lokal kolophon-lokal start` (auch `stop`, `status`) – Testumgebung; `--umgebung echt` für den echten Bestand
- `uv run --directory lokal pytest` – schnelle Tests ohne Dienste
- `uv run --directory lokal pytest -m dienste` – Tests mit Diensten, einige Minuten; die Testumgebung muss gestoppt sein
- `uv run --project lokal python -m kolophon_lokal.serverless pipeline/` – findet Aufrufe, die Databricks Serverless nicht kann
- Funktionstest für Phase 1, vom Server bis zur ISBN-Liste: `uv run --project server --frozen python -m kolophon_lokal.funktionstest 2>&1 | cat` – rund 20 Minuten, die Testumgebung muss gestoppt sein

## Regeln

- Vertrag zuerst: API, Ereignisse und KI-Antworten in `contracts/` ändern, bevor Code folgt.
- `core/` importiert weder Databricks noch Android noch Synology.
- `apps/` und `server/` kennen einander nur über `contracts/`.
- `synology/` enthält keine Fachlogik: speichern, abgleichen, ausliefern. Keine Container.
- Jeder Pipeline-Schritt ist wiederholbar: Ein zweiter Lauf mit denselben Eingaben ändert nichts.
- Sammlungen sind unabhängige Datensätze mit eigenem Schema und eigenem Gold-Layer (Verkauf oder Bibliothek). Keine Abfrage über mehrere Sammlungen. Auf das Synology geht nur die Bibliothek, nie eine Verkaufssammlung.
- Als besonders vorgemerkte Bücher kommen in keine Verkaufsliste, bis ein Mensch entschieden hat.
- Rohdaten werden ergänzt, nie überschrieben. Bestätigte Korrekturen schlagen KI-Ergebnisse.
- Code, Konfiguration und Daten trennen. Schwellenwerte nach `config/`, Prompts nach `prompts/`.
- Unlesbares bleibt leer. Kein Titel und keine ISBN wird geraten.
- Die Regalansicht zeigt nur gescannte Buchrücken, nie gezeichnete oder erzeugte.
- Ideen aus anderen Projekten sind willkommen, fremder Code nur nach Prüfung der Lizenz.
- Kleine Dateien mit einer Aufgabe. Neue Ordner erst, wenn sie Inhalt haben.

## Öffentliches Repository

Nie einchecken: Fotos, Bestandsdaten, Namen, Zugangsdaten, Adressen, Angaben zum Heimnetz. Testdaten sind künstlich.

Die Hooks in `.githooks/` blockieren Commit und Push bei Dateien, die `.gitignore` ausschließt, bei Bildern mit Metadaten und bei erkennbaren Zugangsdaten. Nie umgehen: Ursache beheben oder fragen. Künstliche Testdaten in einem ausgeschlossenen Format bekommen eine eng gefasste Ausnahme in `.gitignore`, die der `sicherheitspruefer` ansieht. Fremde Pull Requests nur auf GitHub lesen, nicht auschecken: Sonst laufen deren Hooks. Namen, Adressen, das Heimnetz, kurze Passwörter und Bestandslisten in Textdateien erkennen sie nicht, darauf achten Mensch und `sicherheitspruefer`.

## Nur mit ausdrücklicher Freigabe

Daten löschen, Migration im echten Bestand, Auslieferung, Kostenlimit erhöhen.

## Ablauf

Issue mit Abnahmekriterien, Plan, Vertrag und fehlschlagende Tests, Umsetzung in kleinen Commits, Prüfung durch Subagents, Pull Request. Claude legt Pull Requests selbst an und führt sie nach bestandener Prüfung ohne Rückfrage zusammen (Skill `pull-request`).

Architekturentscheidungen: Skill `entscheidung`, Dateien in `docs/entscheidungen/`.
