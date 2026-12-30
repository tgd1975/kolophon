# 0004: Lokale Datenbank am Handy

**Status:** vorgeschlagen

## Ausgangslage

Erfasst wird so schnell wie möglich, ohne auf Netz oder Pipeline zu warten. Die Bibliothek soll auch unterwegs nutzbar sein.

## Entscheidung

Die Oberfläche liest nur aus der lokalen Datenbank. Upload und Abgleich laufen im Hintergrund über eine dauerhafte Warteschlange.

## Verworfen

Abfrage des Servers bei jedem Aufruf: blockiert bei schlechtem Netz.

## Folgen

- Die Apps funktionieren ohne Verbindung.
- Der Datenstand kann veraltet sein und muss sichtbar sein.
