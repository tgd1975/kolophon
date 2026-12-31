---
name: konzept
description: Das Konzept von Kolophon ergänzen oder ändern, bevor etwas gebaut wird, und dabei alle Dokumente stimmig halten. Verwenden bei „Konzeptphase“, „nimm das ins Konzept auf“, „schreib das auf, bevor wir es bauen“, „schlag vor, wie wir …“ und bei neuen Ideen für Apps, Pipeline, Verkauf oder Bibliothek.
argument-hint: "<Idee oder Abschnitt>"
---

# Konzept

Auftrag: $ARGUMENTS

## Konzeptphase

Bis „umsetzen“ oder „los“ ändert jede Bitte nur `docs/` und, wo nötig, `README.md`: kein Code, keine Schemas, keine Issues, keine Zeile in `TODO.md`. Das steht in der ersten Statuszeile der Antwort.

## Wohin

| Inhalt | Datei |
| --- | --- |
| was das System tut und warum | `docs/konzept.md` |
| wie es gebaut, getestet und betrieben wird | `docs/architektur.md` |
| eine Architekturentscheidung mit Alternativen | `docs/entscheidungen/`, Skill `entscheidung` |

Neue Themen kommen als Abschnitt ins vorhandene Dokument. Eine eigene Datei erst, wenn ein Abschnitt den Lesefluss sprengt.

## Ablauf

1. Betroffene Abschnitte und Entscheidungen lesen. Widerspricht die Idee einer Entscheidung, das zuerst sagen.
2. Eintragen: Zweck, Ablauf, Grenzen, was ausdrücklich nicht dazugehört. Eine Nebenbemerkung („wir könnten auch …“) bleibt eine Möglichkeit und wird keine Vorgabe.
3. Was noch gebaut werden muss, im Abschnitt „Umsetzung“ einordnen: jede Stufe für sich nützlich, mit prüfbarem Ergebnis.
4. Was nur ein Mensch beantworten kann, unter „Offene Fragen“. Technische Annahmen als Annahme kennzeichnen und sagen, womit sie geprüft werden.
5. Übrige Stellen angleichen: Kurzfassung, Diagramme, Tabellen, Risiken, Übersicht der Entscheidungen, `README.md`.
6. Bei größeren Änderungen den Agent `konzeptpruefer` lesen lassen. Seine Fragen gehen in den Skill `entscheidungsrunde`.
7. Ist der Stand rund, nach Skill `pull-request` auf `main` bringen, ohne Issue.

Aussagen über fremde Dienste, Preise, Limits und Lizenzen nur mit Quelle. Keine privaten Angaben: Das Repository ist öffentlich.
