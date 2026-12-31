---
name: pull-request
description: Eine fertige Änderung selbstständig nach main bringen, also prüfen, committen, pushen, Pull Request anlegen, zusammenführen und aufräumen. Verwenden bei „commit und push“, „PR“, „Pull Request“, „mergen“ und am Ende jedes Schritts.
---

# Pull Request

Claude macht alle Schritte selbst, auch das Zusammenführen, ohne Rückfrage. Nur eigene Zweige und Worktrees anfassen. `gh` ist 2.46: `gh pr checks --json` gibt es nicht, `gh pr edit` scheitert.

1. **Zweig:** Nie direkt auf `main`. Gibt es noch keinen Worktree:

   ```bash
   git fetch -q origin
   git worktree add ../_temp_worktrees/kolophon-<kurzname> -b <kurzname> origin/main
   ```

   Liegen eigene Änderungen schon im Haupt-Ordner, nur diese hinübernehmen: `git stash push -u -- <Dateien>`, im Worktree `git stash pop`.
2. **Testen:** Tests und Prüfungen aus `CLAUDE.md` ausführen. Gibt es für einen Baustein noch keine, das im Pull Request sagen.
3. **Committen:** Zuerst `git status --short` und den Unterschied ganz lesen. Nichts, was `CLAUDE.md` unter „Öffentliches Repository“ ausschließt, auch nicht in Tests, Beispielen und Commit-Texten. Dateien einzeln nennen, nie `git add -A`, nie `git add -f`. Kurzer deutscher Satz ohne Präfix, was die Änderung tut, wie in `git log`.
4. **Reihenfolge:** Ändert ein älterer offener Pull Request dieselben Dateien, auf dessen Merge warten. Danach `git merge origin/main`, kein Rebase, kein Force-Push. Fehlt im Zweig der Ordner `.githooks/`, ebenso zuerst `origin/main` hineinholen, sonst läuft der Schutz vor Fotos und Zugangsdaten nicht.
5. **Prüfen lassen, vor dem ersten Push.** Was gepusht ist, gilt als veröffentlicht.
   - Unterschied und Verlauf ins Scratchpad schreiben: `git diff origin/main...HEAD` und `git log -p origin/main..HEAD`. Der Verlauf zeigt auch, was ein späterer Commit wieder entfernt.
   - `pr-pruefer` und `sicherheitspruefer` immer starten, die übrigen nach der Tabelle im Skill `regie`. `sicherheitspruefer` und `architekturpruefer` haben kein Bash: ihnen die Dateien nennen, dazu den Text für den Pull Request.
   - Befunde beheben. Danach prüft nur, wer einen blockierenden Befund hatte, die Änderung nach. Der `sicherheitspruefer` sieht jede Korrektur an, außer sie übernimmt nur einen von ihm oder `pr-pruefer` vorgeschlagenen Wortlaut; die liest Claude selbst gegen.
   - Steht Privates oder ein Geheimnis in einem Commit, den Zweig vor dem Push ohne diesen Commit neu aufbauen. Ein Folgecommit reicht nicht.
6. **Anlegen:** `git push -u origin <kurzname>`, dann `gh pr create --base main --title "…" --body-file <Datei im Scratchpad>` mit:
   - Anlass und `Closes #<Issue>`, ohne Issue der Auftrag in einem Satz
   - was sich ändert, je Baustein
   - Abnahmekriterien mit dem Test, der sie belegt, soweit es Code gibt
   - bei Änderungen in `contracts/`: verträglich oder nicht, nötige App-Version
   - was geprüft wurde und was nicht prüfbar war
7. **Warten:** Gibt es automatische Prüfungen, `gh pr checks <nr> --watch`. Rot: `gh run view <id> --log-failed`, beheben. Jede Änderung vor dem nächsten Push wie in Schritt 5 ansehen. Nach zwei erfolglosen Versuchen melden.
8. **Zusammenführen:** `gh pr merge <nr> --merge`, wenn alles zutrifft:
   - kein Befund des `sicherheitspruefer` ist offen, und kein anderer Prüfer hat einen offenen Befund, der falsches Verhalten oder einen Regelbruch bedeutet
   - jeder Commit nach der Prüfung wurde nach Schritt 5 angesehen
   - Tests und automatische Prüfungen sind grün, soweit es sie gibt
   - bei Prompt, Modell oder Bildzuschnitt ist die Auswertung nach Skill `prompt-aendern` bestanden
   - es ist der eigene Pull Request, ohne Konflikt

   Sonst beheben oder melden, was fehlt. Löst der Merge etwas aus, das nach `CLAUDE.md` eine ausdrückliche Freigabe braucht (Daten löschen, Migration im echten Bestand, Auslieferung, höheres Kostenlimit), vorher fragen.
9. **Aufräumen:** `gh pr view <nr> --json state` muss `MERGED` zeigen. Dann im Worktree `git status --short --ignored` ansehen: `git worktree remove` löscht ignorierte Dateien ohne Warnung. Liegt dort mehr als Build-Reste und Zwischenspeicher, etwa `data/`, Fotos oder `.env`, anhalten und fragen. Sonst Worktree entfernen, Zweig lokal und auf GitHub löschen und im Haupt-Ordner `git pull --ff-only`, wenn dort `main` ohne fremde Änderungen liegt.
10. **Melden:** eine Zeile mit Link und dem, was jetzt auf `main` ist.

Text ändern: `gh api -X PATCH repos/tgd1975/kolophon/pulls/<nr> -F body=@<Datei>`.
