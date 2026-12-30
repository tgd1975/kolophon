# 0014: Ein Exemplar behält seine Kennung

**Status:** vorgeschlagen

## Ausgangslage

Silber lässt sich neu berechnen, etwa mit neuem Prompt oder Zuschnitt. Korrekturen, Entscheidungen, Status und Notizen hängen aber an einem bestimmten physischen Buch. Liefert ein neuer Lauf andere Rahmen, dürfen sie nicht verwaisen.

## Entscheidung

- Die Kennung eines Exemplars entsteht beim ersten Fund und ändert sich nie.
- Neuberechnung aus denselben Fotos: Zuordnung über Foto und Lage des Rahmens.
- Neue Aufnahme desselben Bodens, auch bei der Inventur: Zuordnung über Standort, Reihenfolge und gelesenen Text.
- Unsichere Zuordnungen gehen als Frage in den Posteingang. Die Pipeline legt dann weder still ein neues Exemplar an noch verschmilzt sie zwei.

## Verworfen

- Kennung aus dem Inhalt berechnen, etwa aus Titel und Position: Sie ändert sich mit jeder besseren Lesung.
- Exemplare bei jedem Lauf neu anlegen: Alle Eingaben von Menschen gingen verloren.

## Folgen

- Korrekturen und Entscheidungen überstehen jede Neuberechnung.
- Die Zuordnung ist ein eigener Pipeline-Schritt mit eigenen Tests und Schwellenwerten.
- Nach größeren Umstellungen im Regal entstehen Rückfragen im Posteingang.
