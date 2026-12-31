# 0015: Übergabe über Dateien, zurück über Tabellen, vorerst kein schneller Weg

**Status:** vorgeschlagen

## Ausgangslage

Server und Pipeline werden getrennt gebaut und müssen lokal und in Databricks gleich zusammenspielen. Der Server hat seine eigene Datenbank, die Pipeline schreibt Delta-Tabellen. Vorgesehen war außerdem ein schneller Weg: Der Server ruft für Regalfotos und einzelne Bücher Mistral selbst auf.

## Entscheidung

- Der Server legt Bilder, eine Abschlussdatei je Aufnahme und eine Datei je Ereignis im Bildspeicher ab und stößt die Pipeline an.
- Die Pipeline schreibt Tabellen und zuletzt `stand.json`. Der Server liest nur die Schichten Technik und Gold Verkauf sowie diese Datei.
- In Phase 1 gibt es keinen schnellen Weg: Auch Regalfoto und einzelnes Buch laufen über die Pipeline.

Die Einzelheiten stehen in `contracts/README.md`.

## Verworfen

- **Schneller Weg im Server:** zwei Stellen, die Mistral aufrufen, Ergebnisse berechnen und Nummern vergeben, mit eigener Wiederholbarkeit und Kostenbremse.
- **Die Pipeline liest die Datenbank des Servers:** Sie hinge an dessen Aufbau, und der Zugang müsste in beiden Umgebungen eingerichtet werden.
- **Der Server schreibt direkt in die Bronze-Tabellen:** Er bräuchte Spark, und zwei Programme schrieben dieselben Tabellen.

## Folgen

- Server und Pipeline kennen einander nur über `contracts/`.
- Die Rückmeldung je Boden dauert so lange wie ein Lauf. Ob das Ziel von ein bis zwei Minuten hält, zeigt der Pilot; in Databricks kommt die Startzeit eines Jobs dazu.
- Ein Ereignis wirkt in Listen und Ansichten erst nach dem nächsten Lauf. Was ein Buch sperrt oder aus dem Verkauf nimmt, berücksichtigt der Server deshalb schon vorher; die Tabelle `verarbeitet` sagt ihm, wann die Pipeline nachgezogen hat.
- Ein schneller Weg bleibt möglich, braucht dann aber eine neue Entscheidung.
