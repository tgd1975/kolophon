# 0023: Der digitale Zwilling entsteht aus Belegen

**Status:** angenommen mit dem Auftrag vom 2.1.2027; Einzelheiten sind Annahmen und lassen sich ändern

## Ausgangslage

Zu jedem Buch soll die ganze Geschichte erhalten bleiben: alle Bilder, Fehlversuche, Lesungen, Korrekturen und
Ortswechsel. Die Daten sollen später auch zum Verbessern der Erkennung dienen. Bronze hebt Fotos, Antworten und Eingaben
schon auf. Nicht aufgehoben wurde, was die KI genau gefragt wurde, was sie dabei überlegte, welcher Beleg zu welchem Buch
gehörte, bevor sich die Zuordnung änderte, und mit welchem Programmstand gerechnet wurde.

## Entscheidung

- Der Zwilling ist **keine zweite Datenhaltung**. Er wird bei Bedarf aus den Tabellen zusammengestellt; was fehlt, schreibt
  die Pipeline ab jetzt mit.
- Dafür kommen nur neue Tabellen dazu: `ki_eingaben`, `ki_prompts`, `ki_aufrufe`, `spuren`, `laeufe`. Keine vorhandene
  Tabelle bekommt eine Spalte, es braucht also keine Migration.
- Gespeichert wird genau das Bild, das die KI bekam, unter seiner Prüfsumme.
- Ansehen und Trainingsdaten macht ein eigenes Werkzeug, `zwilling/`. Es liest nur und schreibt nur in eigene Ordner.
- Wahr ist für Trainingsdaten nur, was ein Mensch bestätigt, ein Scan belegt oder ein Katalog zur sicheren Lesung
  mit demselben Titel und Autor hergibt. Die Herkunft steht bei jedem Beispiel.

## Verworfen

- **Eine Tabelle mit fertigem Lebenslauf:** schneller zu lesen, aber alles stünde doppelt da und müsste bei jeder neuen
  Regel neu geschrieben werden.
- **Zusätzliche Spalten in `ki_antworten`:** kürzer, aber eine Migration im echten Bestand.
- **Nur die Prüfsumme der Eingabe wie bisher:** Bilder ließen sich meist nachrechnen, Texte nicht. Mit jeder Korrektur
  ginge die frühere Frage verloren.
- **Gleich in der Erfassungs-App:** braucht einen neuen Aufruf der API; am Rechner sind Fotos und Verlauf sofort zu sehen.

## Folgen

- Der Speicherbedarf und jede Sicherung wachsen: Zu jedem Regalfoto, jeder Buchseite und jedem eingeordneten Rücken
  kommt das verschickte Bild dazu, je Aufruf einige Kilobyte Text.
- Das Mitschreiben hält keinen Lauf auf: Scheitert es, steht eine Warnung im Protokoll, und der Lauf geht weiter.
  Geschrieben wird gebündelt, nach den bezahlten Antworten. Nach einem Absturz können deshalb einige Überlegungen
  fehlen.
- Für Aufrufe vor dieser Änderung fehlen die Überlegungen für immer. Fragen werden nachgetragen, soweit sie sich noch
  rechnen lassen.
- Jede neue KI-Aufgabe muss sagen, zu welchem Buch sie gehört, sonst fehlt sie im Lebenslauf.
- Ein Lebenslauf zeigt den ganzen Bestand samt Räumen. Er ist privat wie die Fotos und bleibt am Rechner.
