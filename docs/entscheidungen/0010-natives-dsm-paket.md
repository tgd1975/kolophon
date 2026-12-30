# 0010: Natives DSM-Paket in Go mit SQLite

**Status:** vorgeschlagen

## Ausgangslage

Das vorgesehene NAS unterstützt keine Container. Solche Modelle haben meist wenig Speicher und einen schwachen Prozessor.

## Entscheidung

Das Synology-Plugin ist ein natives DSM-Paket. Es enthält ein einziges, statisch gebautes Go-Programm und nutzt SQLite. Es speichert, gleicht ab und liefert aus. Buchbestimmung, KI und Bildverkleinerung bleiben in der Pipeline.

## Verworfen

- **Container:** auf dem NAS nicht möglich.
- **Python auf dem NAS:** Version und Zusatzpakete hängen von Modell und DSM ab.
- **Eigener Kleinrechner als Server:** bleibt die Ausweichlösung, bringt aber ein weiteres Gerät.

## Folgen

- Das Paket muss je Prozessorfamilie gebaut werden.
- Go kommt als weitere Sprache dazu. Deshalb enthält das Plugin keine Fachlogik, und die Vertragstests sichern gleiches Verhalten.
- Aktuelle Go-Versionen machen auf alten 32-Bit-ARM-Modellen Probleme. Zuerst wird ein leeres Testpaket installiert.
