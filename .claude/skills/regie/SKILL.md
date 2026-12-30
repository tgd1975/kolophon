---
name: regie
description: Die Umsetzung einer entschiedenen Stufe oder einer Liste von Issues steuern, also planen, Agents umsetzer beauftragen, prüfen lassen, Pull Requests zusammenführen. Verwenden im Haupt-Chat bei „umsetzen“, „los“, „setze alles um“, „beauftrage die Umsetzung“.
argument-hint: "<Stufe oder Issue-Nummern>"
---

# Regie

Auftrag: $ARGUMENTS

Der Haupt-Chat plant, beauftragt und prüft, bis das Ziel erreicht ist. Die Umsetzung macht der Agent `umsetzer`. Kleinigkeiten erledigt der Haupt-Chat selbst.

## 1. Planen

1. Stufe aus „Umsetzung“ in `docs/konzept.md` in Schritte teilen, je Schritt ein Issue und ein Pull Request. Eine Vertragsänderung ist ein eigener Schritt und kommt zuerst.
2. Berührt ein Schritt eine offene Frage oder eine Entscheidung mit Status `vorgeschlagen`, zuerst Skill `entscheidungsrunde`.
3. `git worktree list`, `gh pr list` und `gh issue list` ansehen. Was ein anderer Chat bearbeitet, gehört ihm.
4. Plan vorlegen: Schritte, Abnahmekriterien, Reihenfolge, grobe Dauer, Kosten für KI-Aufrufe. **Auf Freigabe warten.**
5. Danach fehlende Issues mit Ziel und prüfbaren Abnahmekriterien anlegen. Issues sind öffentlich: keine privaten Angaben.
6. Schritte in `TODO.md` eintragen, eine Zeile je Schritt mit Link zum Issue. `TODO.md` ändert nur die Regie, im Zweig des jeweiligen Schritts.

Gleichzeitig läuft nur, was keine Datei teilt und nicht auf denselben Vertrag wartet. Im Zweifel nacheinander.

## 2. Beauftragen

Agent `umsetzer`, der Auftrag enthält nur das Fachliche:

```text
Schritt: #12 (Warteschlange der Erfassungs-App)
Fertig, wenn: <Abnahmekriterien>
Entschieden, nicht neu aufrollen: 0004 (lokale Datenbank), …
Grenzen: nichts an contracts/ ändern; …
Skill: api-aendern | pipeline-schritt | katalog-anbinden | prompt-aendern | keiner
Zweig: warteschlange, Worktree ../_temp_worktrees/kolophon-warteschlange
```

Vorgaben des Menschen wörtlich weitergeben.

## 3. Prüfen

Passende Agents gleichzeitig starten, mit Worktree, Zweig und Issue:

| Agent | Wann |
| --- | --- |
| `pr-pruefer` | immer |
| `sicherheitspruefer` | immer, das Repository ist öffentlich |
| `testpruefer` | bei neuem oder geändertem Verhalten |
| `architekturpruefer` | wenn mehr als ein Baustein oder `contracts/` betroffen ist |
| `ki-auswerter` | bei Prompt, Modell oder Bildzuschnitt; vorher Kosten nennen |

`sicherheitspruefer` und `architekturpruefer` haben kein Bash. Ihnen den Unterschied als Datei mitgeben: `git diff origin/main...<zweig>` ins Scratchpad schreiben und den Pfad nennen.

Befunde selbst gegenlesen, dann gesammelt in einer Nachricht an denselben Umsetzer (`SendMessage`). Nach Korrekturen nur die Änderung prüfen, keine neue volle Runde. Scheitert dieselbe Korrektur zweimal, anhalten und melden.

## 4. Nach main bringen

Pull Request nach Skill `pull-request`. Die Regie legt ihn an und führt ihn ohne Rückfrage zusammen, sobald die Prüfungen bestanden sind. Agents führen nicht zusammen. Schritte, die darauf aufbauen, starten nach dem Merge.

## 5. Melden

- Je Schritt eine Zeile: „#12 (Warteschlange) ist auf main“ mit Link zum Pull Request.
- Geht etwas aus dem Konzept nachweislich nicht, sofort melden, mit Beleg und Vorschlag.
- Was nur ein Mensch prüfen kann (echtes Handy, echtes Regal, NAS), nennen und unter „Für dich“ in `TODO.md` eintragen.
- Daten löschen, Migration im echten Bestand, Auslieferung und höheres Kostenlimit sind durch „umsetzen“ nicht freigegeben.
