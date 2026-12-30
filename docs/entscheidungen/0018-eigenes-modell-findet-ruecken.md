# 0018: Buchrücken findet ein eigenes Erkennungsmodell

**Status:** vorgeschlagen

## Ausgangslage

Bisher sollte Mistral auf einem Regalfoto jeden Buchrücken einrahmen und danach lesen. Große Sprachmodelle rahmen viele schmale, schräge Gegenstände ungenau ein. Das Finden von Buchrücken ist dagegen eine übliche Aufgabe für ein kleines Erkennungsmodell.

## Entscheidung

- Ein eigenes kleines Modell liefert je Buchrücken einen gedrehten Rahmen. Mistral liest nur noch die freigestellten Rücken.
- Dasselbe Modell läuft am Handy auf der GPU, für die Rückmeldung beim Fotografieren, und in der Pipeline. Maßgeblich ist das Ergebnis der Pipeline, weil sie aus dem Originalfoto jederzeit neu freistellen kann.
- Trainiert wird zuerst mit erzeugten Regalbildern, deren Rahmen bekannt sind, danach mit echten Fotos.
- Das Modell hängt wie Mistral an einem Anschluss.
- Verwendet wird nur ein Ausgangsmodell, dessen Lizenz zur MIT-Lizenz des Projekts passt.

## Verworfen

- Rahmen von Mistral: ungenauer, langsamer, kostet je Foto, keine Rückmeldung ohne Netz. Bleibt als Ersatz möglich.
- Nur am Handy erkennen: Ein später verbessertes Modell könnte alte Fotos nicht neu freistellen.
- Die TPU des Pixel 9: laut Konzept für eigene Modelle nicht zugänglich. Die GPU genügt für diese Aufgabe.

## Folgen

- Genauere Rahmen und weniger Aufrufe bei Mistral.
- Die App zeigt beim Fotografieren, wie viele Rücken erkannt sind.
- Ein Modell muss trainiert, gemessen und in zwei Fassungen gepflegt werden.
- Erzeugte Bilder sehen anders aus als echte Regale. Ohne Nachtrainieren mit echten Fotos ist die Trefferquote vermutlich zu niedrig.
- Gewichte, die mit echten Fotos trainiert sind, werden erst veröffentlicht, wenn geklärt ist, dass sie nichts über den Bestand verraten.
