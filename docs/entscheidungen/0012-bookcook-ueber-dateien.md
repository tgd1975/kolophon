# 0012: Austausch mit BOOKcook über Dateien und Profile

**Status:** vorgeschlagen

## Ausgangslage

Import und Export für BOOKcook sind Pflicht. Eine Programmierschnittstelle ist nicht dokumentiert. Belegt sind ein Textexport und ein CSV-Import mit Semikolon und Feldnamen in der ersten Zeile. Felder lassen sich in BOOKcook umbenennen.

## Entscheidung

- Der Austausch läuft über Dateien, von Hand angestoßen, in beide Richtungen.
- Spalten, Reihenfolge und Zeichensatz stehen in einem Profil, getrennt vom Code.
- Ein Import zeigt zuerst eine Vorschau. Bestätigte Angaben überschreibt er nie still.
- Unbekannte Spalten werden gemeldet und aufgehoben.
- Lesestatus, Bewertung und Notizen bleiben auf dem Synology.
- Der Import gehört zur Bibliothek, nicht zu einer Verkaufssammlung. Ein Export der Inventarliste ist für jede Sammlung möglich; die Datei holt ein Mensch selbst ab, auf das Synology gelangt dadurch nichts.

## Verworfen

Direkter Zugriff auf die BOOKcook-Datenbank: Das Format ist nicht dokumentiert und kann sich mit jeder Version ändern.

## Folgen

- Für jede BOOKcook-Version braucht es ein Profil und eine künstliche Beispieldatei.
- Ein Test exportiert, importiert und vergleicht.
- Offen, bis eine echte Exportdatei vorliegt: genaue Feldnamen, Zeichensatz, Zuordnung der Cover.
