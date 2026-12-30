# 0005: Änderungen als Ereignisse

**Status:** vorgeschlagen

## Ausgangslage

Änderungen kommen verspätet, doppelt oder über verschiedene Backends an.

## Entscheidung

Jede Änderung ist ein Ereignis mit eigener Kennung, Gerät und Zeitpunkt. Eine Kennung zählt nur einmal.

- Bei Angaben und Notizen gilt die jüngste Änderung je Feld.
- Bestätigte Angaben schlagen KI-Ergebnisse, auch wenn diese später eintreffen.

## Verworfen

Ganze Einträge überschreiben: Gleichzeitige Änderungen gingen verloren.

## Folgen

- Wiederholtes Senden ist unschädlich.
- Der aktuelle Stand muss aus Ereignissen berechnet werden.
- Falsch gehende Uhren auf Geräten können die Reihenfolge verfälschen. Das ist noch zu lösen.
