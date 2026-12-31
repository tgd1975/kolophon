---
name: entscheidungsrunde
description: Offene Fragen oder Befunde zu Konzept und Architektur als nummerierte Punkte vorlegen, die Antworten auswerten und in docs/ eintragen. Verwenden bei „review“, „was ist offen“, „was fehlt“, vor größeren Änderungen mit mehreren Ermessensfragen und wenn die Antwort „ad 1 …, ad 2 …“ lautet.
argument-hint: "[Thema, z. B. Verkauf]"
---

# Entscheidungsrunde

Thema: $ARGUMENTS

## 1. Vorlegen

- Zuerst lesen: „Offene Fragen“ in `docs/konzept.md`, Dateien mit Status `vorgeschlagen` in `docs/entscheidungen/`, bei größeren Runden die Befunde des Agents `konzeptpruefer`.
- Höchstens etwa zehn Punkte, die wichtigsten zuerst. Je Punkt: Befund mit Fundstelle, Folge des Nichtstuns, Vorschlag mit Empfehlung zuerst.
- Als Formular fragen (`AskUserQuestion`), höchstens vier Fragen auf einmal, jede für sich verständlich. Die nächste Runde erst nach den Antworten.
- Der Mensch entscheidet: Nutzen, Aussehen, Wortlaut, Kosten, Verkaufsregeln, Umgang mit besonderen Büchern, was gespeichert oder gelöscht wird, Schwellenwerte.
- Claude entscheidet Technik ohne solche Folgen und nennt sie am Ende als „entschieden: …“, damit Widerspruch möglich ist.
- Was erst ein Test oder der Pilot klärt, nicht fragen, sondern als Prüfschritt vorschlagen.

## 2. Antworten auswerten

| Antwort | Bedeutung |
| --- | --- |
| `ack`, `ja`, `ok` | Vorschlag eintragen |
| `mir egal`, `du entscheidest` | Claude entscheidet, begründet kurz und trägt ein |
| `keine ahnung worum es geht` | ohne Fachwörter neu erklären, nicht eintragen |
| Gegenfrage | erst beantworten, dann neu vorschlagen |
| `… ist muss` | feste Anforderung, nicht ausweichen |
| keine Antwort | offen lassen und in der Rückmeldung nennen |

## 3. Eintragen

- **Architektur:** Skill `entscheidung`. Eine Zustimmung setzt den Status auf `angenommen`. Die Übersicht in `docs/architektur.md` angleichen.
- **Inhalt:** in den passenden Abschnitt von `docs/konzept.md`, mit kurzem Grund. Die Frage aus „Offene Fragen“ entfernen.
- Übrigen Text angleichen, damit nichts Widersprechendes stehen bleibt.
- **Privates nie eintragen.** Das Repository ist öffentlich. Namen, Orte, Autoren oder Themen, die ein Buch persönlich besonders machen, gehören nach `data/` im Haupt-Ordner (von Git ausgeschlossen), nie in einen Worktree, der später gelöscht wird. Im Konzept steht nur die allgemeine Regel.

## 4. Zurückmelden

Änderungen in `docs/` am Ende der Runde nach Skill `pull-request` auf `main` bringen. Je Punkt eine Zeile: eingetragen (wo), entschieden von Claude, oder offen mit Grund. Umgesetzt wird erst nach „umsetzen“ oder „los“ mit dem Skill `regie`.
