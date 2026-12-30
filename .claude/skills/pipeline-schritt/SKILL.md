---
name: pipeline-schritt
description: Einen Schritt der Databricks-Pipeline zwischen Bronze, Silber und Gold anlegen oder ändern.
---

# Pipeline-Schritt

1. Eingabe, Ausgabe, Schlüssel und Schicht festlegen. Bronze nur ergänzen.
2. Schema in `contracts/` anlegen oder erweitern.
3. Fachlogik nach `core/`, der Schritt in `pipeline/` ruft sie nur auf. Keine Logik in Notebooks.
4. Wiederholbarkeit sicherstellen: stabiler Schlüssel, zweiter Lauf ohne Änderung.
5. Bestätigte Korrekturen vor KI-Ergebnissen anwenden.
6. Datenprüfungen ergänzen: Pflichtfelder, gültige ISBN, kein Exemplar ohne Standort.
7. Tests mit künstlichen Daten: Normalfall, leere Eingabe, doppelter Lauf, fehlerhafte KI-Antwort.
8. Aufnahme-Kennung in Protokoll und Fehlern mitführen.
