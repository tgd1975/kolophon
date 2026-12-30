# 0006: Fester Workflow, Agent nur für schwierige Fälle

**Status:** vorgeschlagen

## Ausgangslage

Die meisten Schritte sind vorhersehbar. Nur die Suche nach schwer bestimmbaren Ausgaben verläuft je Buch anders.

## Entscheidung

Die Pipeline ist ein fester Workflow mit einzelnen Modellaufrufen und festem Antwortschema. Ein Agent mit Katalogsuche übernimmt nur Fälle, die danach offen sind. Er hat höchstens zehn Suchschritte und ein Kostenlimit je Buch und liefert nur Vorschläge.

## Verworfen

Ein Agent für den ganzen Ablauf: Kosten und Ergebnis wären schwer vorhersehbar.

## Folgen

- Jeder Schritt lässt sich einzeln messen.
- Verkaufswege entscheidet eine Konfiguration, keine KI.
