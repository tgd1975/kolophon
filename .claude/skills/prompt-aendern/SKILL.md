---
name: prompt-aendern
description: Prompt, KI-Modell oder Bildzuschnitt ändern und gegen den geprüften Vergleichsbestand messen. Verwenden bei jeder Änderung, die KI-Ergebnisse beeinflussen kann.
---

# Prompt oder Modell ändern

1. Neue Version in `prompts/` anlegen. Bestehende Versionen nie überschreiben.
2. In einem Satz festhalten, welcher Fehler behoben werden soll.
3. Kosten der Auswertung schätzen und nennen. Über dem Limit aus `config/` nachfragen.
4. Alte und neue Version mit demselben Bestand auswerten.
5. Je Sprache vergleichen: richtige Titel, erfundene Titel, übersehene Bücher, Kosten je Buch.
6. Sperre: Verliert eine Sprache mehr als zwei Prozentpunkte, neue Version nicht aktivieren.
7. Berichten: Tabelle alt gegen neu, drei typische verbleibende Fehler, Empfehlung.

Den zurückgehaltenen Teil des Bestands nur für die abschließende Messung verwenden, nie zum Verbessern.
