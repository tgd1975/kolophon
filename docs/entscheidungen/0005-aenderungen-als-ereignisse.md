# 0005: Änderungen als Ereignisse

**Status:** vorgeschlagen

## Ausgangslage

Änderungen kommen verspätet, doppelt oder über verschiedene Backends an.

## Entscheidung

Jede Änderung ist ein Ereignis mit eigener Kennung, Gerät und Zeitpunkt. Eine Kennung zählt nur einmal.

- Bei Angaben und Notizen gilt die jüngste Änderung je Feld. Maßgeblich ist die Reihenfolge, in der die zuständige Seite die Ereignisse erhält, nicht die Uhr des Geräts.
- Bestätigte Angaben schlagen KI-Ergebnisse, auch wenn diese später eintreffen.

## Verworfen

Ganze Einträge überschreiben: Gleichzeitige Änderungen gingen verloren.

## Folgen

- Wiederholtes Senden ist unschädlich.
- Der aktuelle Stand muss aus Ereignissen berechnet werden.
- Der Zeitpunkt des Geräts dient nur der Anzeige. Eine Änderung, die lange ohne Netz am Handy lag, kann dadurch eine neuere überschreiben. Bei wenigen Geräten im Haushalt ist das hingenommen.
