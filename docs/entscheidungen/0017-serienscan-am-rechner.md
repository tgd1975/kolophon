# 0017: Serien-Scan als eigenes Programm am Rechner

**Status:** vorgeschlagen

## Ausgangslage

In die ISBN-Liste kommen nur gescannte Bücher. Ganze Kästen sollen sich Buch für Buch scannen lassen, ohne dazwischen
etwas anzutippen. Eine Webcam ist da, die Erfassungs-App kann das noch nicht. Der Mensch hat entschieden: Webcam
zuerst, Handy später.

## Entscheidung

- `serienscan/` ist ein eigenes Programm am Rechner mit Webcam: Python, Bedienung über eine Seite, die nur am eigenen
  Rechner erreichbar ist.
- Es ist neben den zwei Apps ([0009](0009-zwei-apps.md)) ein dritter Client und spricht mit dem Server nur über
  `contracts/`.
- Die Zuordnung eines Scans zum Buch liegt in `core/`. Titel zur ISBN holt es über die Kataloganschlüsse aus
  `pipeline/`, ohne Spark.

## Verworfen

- **Zuerst in der Erfassungs-App:** Das Handy hätte man ohnehin dabei, aber Bedienung, Zuordnung und Töne wären neu in
  Kotlin zu bauen, und die vorhandene Webcam bliebe ungenutzt.
- **Teil des Servers:** Der Server läuft in Phase 2 in Databricks, wo keine Kamera hängt.

## Folgen

- Ein weiterer Client, der den Regeln des Vertrags für eigene Eingaben und Ablehnungen folgen muss.
- Läuft nur unter Linux und braucht einen eigenen Geräteschlüssel.
- `serienscan/` hängt an `pipeline/`: Änderungen an den Kataloganschlüssen betreffen beide.
- Soll das Handy dieselbe Zuordnung bekommen, kommt die Regel vorher in den Vertrag: Die Apps sind in Kotlin und
  verwenden `core/` nicht.
- Den Namen zur ISSN holt `serienscan/` selbst aus der Zeitschriftendatenbank; die Pipeline braucht diesen Anschluss nicht.
