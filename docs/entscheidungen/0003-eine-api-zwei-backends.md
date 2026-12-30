# 0003: Eine API, zwei Backends

**Status:** vorgeschlagen

## Ausgangslage

Der Verkauf soll ohne NAS funktionieren, die Bibliothek dauerhaft und ohne Databricks. Apps auf der kostenlosen Databricks-Version stoppen nach 24 Stunden.

## Entscheidung

- Erfassung und Verkauf laufen über Databricks.
- Die Bibliothek läuft über das Synology-Plugin.
- Beide bieten dieselbe API an und melden selbst, welche Funktionen sie können.
- KI ruft nur die Databricks App auf. Das Plugin reicht Scans weiter.

## Verworfen

- Eigene Anbindung je Backend: führt zu Sonderfällen in den Apps.
- Alles über Databricks: Die Bibliothek stünde bei jedem Stopp still.

## Folgen

- Die Bibliotheks-App lässt sich bei Bedarf auf Databricks umstellen.
- Jedes Backend muss die Vertragstests für seine Funktionen bestehen.
