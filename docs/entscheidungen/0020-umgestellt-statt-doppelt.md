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

- Zwei echte gleiche Exemplare, die an verschiedenen Tagen fotografiert werden, gelten zuerst als eines. Der Hinweis im
  Posteingang oder das nächste Foto des alten Platzes deckt das auf.
- Treffen Fotos verspätet ein, kann die Reihenfolge das Ergebnis ändern.
- Jeder Vergleich ist ein zusätzlicher Aufruf des Modells.
- Die Regel braucht den Regalplan ([0018](0018-regalplan-neben-dem-standort.md)), sonst ist die Wohnung unbekannt.
