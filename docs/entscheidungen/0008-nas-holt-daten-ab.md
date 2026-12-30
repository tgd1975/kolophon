# 0008: Das NAS holt Daten in Intervallen ab

**Status:** vorgeschlagen

## Ausgangslage

Ein NAS im Heimnetz ist von außen oft nicht erreichbar. Jeder Abgleich verbraucht Databricks-Kontingent.

## Entscheidung

Das Synology-Plugin baut die Verbindung auf. Es liest stündlich eine kleine Datei mit der letzten Änderungsnummer und holt nur bei Änderungen Daten und Thumbnails. Zurück gehen Korrekturen, Standort, Status und neue Scans.

## Verworfen

Databricks schickt Daten an das NAS: Dafür müsste das Heimnetz von außen erreichbar sein.

## Folgen

- Keine Freigabe im Router nötig.
- Die Bibliothek ist höchstens so aktuell wie der letzte Abgleich.
- Notizen und Lesestatus bleiben auf dem NAS.
