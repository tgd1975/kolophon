---
name: version-ausliefern
description: Eine Version von Pipeline, Server, Synology-Plugin oder App vorbereiten und nach Freigabe ausliefern.
disable-model-invocation: true
---

# Version ausliefern

1. Umfang bestimmen: welche Bausteine, welche Änderungen seit der letzten Version.
2. Alle Tests und bei KI-Änderungen die Auswertung ausführen. Bei Rot anhalten.
3. Verträglichkeit prüfen: Funktionieren die installierten Apps mit dem neuen Backend?
4. Bei Datenbankänderungen: Sicherung vorhanden und Migration an einer Kopie getestet?
5. Version und Änderungsprotokoll vorbereiten.
6. Rückweg beschreiben: Wie kommt man in wenigen Minuten zur alten Version?
7. Zusammenfassung zeigen und auf ausdrückliche Freigabe warten.
8. Ausliefern, danach einen Testkasten vom Foto bis zum Report durchlaufen lassen.
