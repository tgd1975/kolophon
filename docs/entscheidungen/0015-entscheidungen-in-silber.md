# 0015: Menschliche Entscheidungen liegen in Silber

**Status:** vorgeschlagen

## Ausgangslage

Gold soll sich jederzeit neu berechnen lassen. Bisher standen dort auch Eingaben, etwa ob ein Ankäufer ein Buch angenommen hat.

## Entscheidung

Alles, was ein Mensch festlegt, wird als Ereignis in Silber gespeichert: Korrekturen in `korrekturen`, Entscheidungen in `entscheidungen`. Gold liest daraus und enthält nichts, was nur dort steht.

## Verworfen

Entscheidungen in den Gold-Tabellen: Eine Neuberechnung würde sie löschen oder müsste sie mühsam aussparen.

## Folgen

- Gold lässt sich ohne Verlust löschen und neu aufbauen.
- Eine Tabelle mehr in Silber, und Gold braucht eine Verknüpfung mehr.
