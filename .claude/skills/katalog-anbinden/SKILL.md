---
name: katalog-anbinden
description: Einen neuen Buchkatalog als austauschbaren Anschluss ergänzen, etwa für Italienisch oder Spanisch.
---

# Buchkatalog anbinden

1. Offizielle Dokumentation lesen: Zugang, Abfragelimit, Lizenz der Daten, Regeln zum Speichern. Quellen und Datum notieren.
2. Angaben zu den eigenen Büchern (Titel, Autor, Verlag, Jahr, ISBN) werden gespeichert, auch wenn der Katalog keine Lizenz nennt. Nur wenn er Abfrage oder Speichern ausdrücklich verbietet oder die Schnittstelle inoffiziell ist, anhalten und nachfragen.
3. Anschluss nach dem Muster der vorhandenen Kataloge anlegen. `core/` bleibt unverändert.
4. Antworten auf das gemeinsame Schema abbilden. Originalschreibweise und Umschrift erhalten.
5. Abfragelimit, Zeitlimit, Wiederholung und Zwischenspeicher einbauen.
6. Tests mit gespeicherten Beispielantworten: genauer Treffer, mehrere Ausgaben, kein Treffer, Fehler. Tests greifen nie auf das Netz zu.
7. Sprache und Reihenfolge in `config/` eintragen.
8. Berichten: Abdeckung in einer Stichprobe, Limits, offene rechtliche Fragen.
