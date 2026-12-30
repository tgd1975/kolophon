# 0001: Ein Repository

**Status:** vorgeschlagen

## Ausgangslage

API, Server, Pipeline und zwei Apps hängen am selben Vertrag und werden meist gemeinsam geändert.

## Entscheidung

Alles liegt in einem Repository.

## Verworfen

Getrennte Repositories je Baustein: Jede Vertragsänderung bräuchte mehrere abgestimmte Pull Requests.

## Folgen

- Eine Änderung am Vertrag und alle Anpassungen stehen in einem Pull Request.
- Automatische Prüfungen müssen erkennen, welche Bausteine betroffen sind, sonst werden sie langsam.
