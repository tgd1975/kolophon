# Kolophon

Pipeline und zwei Android-Apps, die aus Regalfotos eine Bibliothek machen. Details: `docs/konzept.md` und `docs/architektur.md`.

Stand: Konzept, noch kein Code. Build- und Testbefehle hier eintragen, sobald es sie gibt. Keine Befehle erfinden.

## Regeln

- Vertrag zuerst: API, Ereignisse und KI-Antworten in `contracts/` ändern, bevor Code folgt.
- `core/` importiert weder Databricks noch Android noch Synology.
- `apps/` und `server/` kennen einander nur über `contracts/`.
- `synology/` enthält keine Fachlogik: speichern, abgleichen, ausliefern. Keine Container.
- Jeder Pipeline-Schritt ist wiederholbar: Ein zweiter Lauf mit denselben Eingaben ändert nichts.
- Sammlungen sind unabhängige Datensätze mit eigenem Schema und eigenem Gold-Layer (Verkauf oder Bibliothek). Keine Abfrage über mehrere Sammlungen. Auf das Synology geht nur die Bibliothek, nie eine Verkaufssammlung.
- Als besonders vorgemerkte Bücher kommen in keine Verkaufsliste, bis ein Mensch entschieden hat. Ungeprüfte und unbestimmte Bücher auch nicht.
- Ein Exemplar behält seine Kennung über jede Neuberechnung. Eingaben von Menschen liegen in Silber, Gold ist nur abgeleitet.
- KI-Antworten je Bild, Modell und Prompt-Version nur einmal holen, danach aus Bronze lesen.
- Rohdaten werden ergänzt, nie überschrieben. Bestätigte Korrekturen schlagen KI-Ergebnisse.
- Code, Konfiguration und Daten trennen. Schwellenwerte nach `config/`, Prompts nach `prompts/`.
- Unlesbares bleibt leer. Kein Titel und keine ISBN wird geraten.
- Die Regalansicht zeigt nur gescannte Buchrücken, nie gezeichnete oder erzeugte.
- Ideen aus anderen Projekten sind willkommen, fremder Code nur nach Prüfung der Lizenz.
- Kleine Dateien mit einer Aufgabe. Neue Ordner erst, wenn sie Inhalt haben.

## Öffentliches Repository

Nie einchecken: Fotos, Bestandsdaten, Namen, Zugangsdaten, Adressen, Angaben zum Heimnetz. Testdaten sind künstlich.

## Nur mit ausdrücklicher Freigabe

Daten löschen, Migration im echten Bestand, Auslieferung, Kostenlimit erhöhen.

## Ablauf

Reihenfolge und Pakete: `docs/umsetzungsplan.md`. Je Paket: Issue mit Abnahmekriterien selbst anlegen, Vertrag und fehlschlagende Tests, Umsetzung in kleinen Commits, Prüfung durch Subagents. Ein Pull Request je Strang und Meilenstein. Zusammengeführt wird vom Menschen.

Parallel bauen: Nach Phase 1 laufen die Stränge aus dem Umsetzungsplan gleichzeitig, je Strang ein eigener Ordner, ein eigener Branch und eine eigene Arbeitskopie. Kein Strang liest den Code eines anderen, nur `contracts/`. Vertragsänderungen einzeln und zuerst in den Hauptstand. Gegen Attrappen bauen statt auf einen anderen Strang zu warten.

Erst bauen, dann anpassen: Kein Paket wartet auf Zugriffstest, Pilot oder eine Entscheidung. Gebaut wird gegen künstliche Daten und Attrappen; Ergebnisse aus Test und Pilot führen nach den Tabellen im Umsetzungsplan zu Umbauten.

Den Menschen so wenig wie möglich beanspruchen: nicht je Paket auf Freigabe warten, Nachweise selbst ausführen und belegen. Fragen nur, wenn etwas Geld kostet, unter „Nur mit ausdrücklicher Freigabe“ fällt oder nur ein Mensch es tun kann; solche Bitten zu den Terminen im Umsetzungsplan bündeln.

Der Mensch liest keinen Code. Er prüft, ob die Funktion tut, was die Abnahmekriterien sagen. Für den Code bist du verantwortlich: Tests, Vertragstests, Auswertung der KI und die Prüfer-Subagents müssen grün sein, bevor du etwas vorlegst. Jeder Pull Request beschreibt in Alltagssprache, was jetzt geht, zeigt die Belege und sagt, wie man es ausprobieren kann. Rückfragen zu Code, Benennung oder Aufbau stellst du nicht; nur zu Verhalten, das die Abnahmekriterien offen lassen.

Architekturentscheidungen: Skill `entscheidung`, Dateien in `docs/entscheidungen/`.
