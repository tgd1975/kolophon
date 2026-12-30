# 0015: Menschliche Entscheidungen liegen in Silber

**Status:** vorgeschlagen

## Ausgangslage

Gold soll sich jederzeit neu berechnen lassen. Bisher standen dort auch Eingaben: ob ein Ankäufer ein Buch angenommen hat und was mit einem besonderen Buch geschieht.

## Entscheidung

Alles, was ein Mensch festlegt, wird als Ereignis in Silber gespeichert: Korrekturen in `korrekturen`, Vormerkungen und Entscheidungen in `entscheidungen`. Gold liest daraus und enthält nichts, was nur dort steht.

## Verworfen

Entscheidungen in den Gold-Tabellen: Eine Neuberechnung würde sie löschen oder müsste sie mühsam aussparen.

## Folgen

- Gold lässt sich ohne Verlust löschen und neu aufbauen.
- Eine Tabelle mehr in Silber, und Gold braucht eine Verknüpfung mehr.
- Die Verkaufssperre aus 0013 stützt sich auf `entscheidungen`.
