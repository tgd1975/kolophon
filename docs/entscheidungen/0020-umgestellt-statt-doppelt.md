# 0020: Im Zweifel umgestellt, nicht doppelt

**Status:** angenommen

## Ausgangslage

Ein Buch wird an einem anderen Platz gesehen, als im Bestand steht. Bisher zählte nur der Kasten: Passte dort keines,
entstand ein zweites Exemplar. Wer Bücher umstellt und noch einmal fotografiert oder scannt, hätte sie doppelt.

## Entscheidung

- Innerhalb einer Wohnung gilt ein gleiches Buch an einem anderen Platz als **umgestellt**. Das Programm darf das selbst
  entscheiden, denn es lässt sich mit „Doch zwei Bücher“ berichtigen.
- Zwei Exemplare sind es, wenn beide zugleich fotografiert sind, wenn die Rücken deutlich verschieden sind, oder wenn der
  alte Platz das Buch zeigt, ohne dass er je ohne das Buch fotografiert war.
- Die Rücken vergleicht das Bildmodell, und nur, wenn ISBN oder Titel, Autor und Band schon passen.
- Jede Sichtung wird einmal entschieden und gespeichert. Aus zwei Exemplaren macht das Programm nie eines.
- Beim Trennen behält das alte Exemplar alle Eingaben. Für die Sperre ([0013](0013-besondere-buecher-sperren.md)) zählen
  beide als dasselbe Buch.

## Verworfen

- **Im Zweifel doppelt:** Falsche Doppel fallen erst bei der Inventur auf, und jedes müsste ein Mensch auflösen.
- **Immer fragen:** Nach dem Umstellen eines Kastens wären das Dutzende Fragen.
- **Bildvergleich ohne Modell:** In einer Messung an 45 gleichen und rund 630 verschiedenen Paaren taugte die Farbe nicht,
  und der Vergleich markanter Bildpunkte verfehlte etwa jedes zehnte gleiche Paar.
- **Jeden Lauf alles neu entscheiden:** unabhängig von der Reihenfolge des Eintreffens, aber die Regeln wurden zu
  verwickelt, um sie sicher zu bauen.

## Folgen

- Zwei echte gleiche Exemplare, die an verschiedenen Tagen fotografiert werden, gelten zuerst als eines. Passen die
  Rücken zusammen, meldet das niemand; es zeigt sich beim nächsten Foto des alten Platzes, oder du trennst sie beim Buch.
- Treffen Fotos verspätet ein, kann die Reihenfolge das Ergebnis ändern.
- Jeder Vergleich ist ein zusätzlicher Aufruf des Modells.
- Ein schlecht ausgeschnittener Rücken kann als verschieden gelten; dann entsteht ein eigenes Buch.
- Bei mehreren Wohnungen braucht die Regel den Regalplan ([0018](0018-regalplan-neben-dem-standort.md)).
- Anders als bei Korrekturen ([0005](0005-aenderungen-als-ereignisse.md)) zählt auf eine Frage die erste wirksame Antwort, denn
  danach gibt es die Frage nicht mehr. Berichtigt wird mit „Doch zwei Bücher“ oder einem neuen Standort.
