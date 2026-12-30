---
name: api-aendern
description: Gemeinsame API, Ereignisse oder Schemas in contracts/ ändern oder erweitern. Verwenden, sobald eine Änderung Server, Pipeline und Apps gemeinsam betrifft.
---

# API ändern

1. Betroffene Dateien in `contracts/` und alle Nutzer in `server/`, `pipeline/`, `synology/` und `apps/` suchen.
2. Verträglichkeit bestimmen. Innerhalb von `v1` nur ergänzen: neue Aufrufe, neue optionale Felder. Umbenennen, Entfernen oder ein neues Pflichtfeld braucht eine neue Hauptversion. Dann anhalten und nachfragen.
3. Vertrag ändern und mindestens ein Beispiel für Erfolg und Fehler ergänzen.
4. Vertragstests schreiben. Sie müssen zuerst fehlschlagen.
5. Server anpassen, dann Synology-Plugin, dann Apps.
6. Prüfen, dass `GET /v1/info` neue Fähigkeiten meldet und alte Apps sie ignorieren.
7. Berichten: was sich ändert, ob es verträglich ist, welche App-Version nötig ist.
