# 0016: Databricks und Mistral sind gesetzt

**Status:** angenommen

## Ausgangslage

Die Datenmenge ist klein, rund 3.000 Bücher. Technisch ginge es auch ohne Databricks und mit einem anderen Bildmodell.

## Entscheidung

Die Pipeline läuft auf Databricks mit Bronze, Silber und Gold, gelesen wird mit Mistral Large 4. Das ist eine Vorgabe des Auftraggebers und steht nicht zur Wahl.

## Verworfen

- Pipeline nur lokal, etwa auf einem Kleinrechner: weniger Teile, aber nicht gewollt.
- Anderes Bildmodell: bleibt über den Anschluss möglich, ist aber nicht der Ausgangspunkt.

## Folgen

- Das Projekt hängt an den Grenzen der Free Edition: Internetzugriff, Kontingent, Stopp der App nach 24 Stunden, mögliche Löschung ungenutzter Konten.
- Mehr Aufwand als für die Datenmenge nötig.
- Die Fachlogik bleibt nach 0002 ohne Plattform, damit ein Wechsel möglich ist.
