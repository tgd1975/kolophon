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

2. **Prüfen:** Tests und Prüfungen aus `CLAUDE.md` ausführen. Gibt es für einen Baustein noch keine, das im Pull Request sagen.
3. **Inhalt ansehen:** `git status --short` und `git diff origin/main` ganz lesen. Keine Fotos, Bestandsdaten, Namen, Zugangsdaten, Adressen oder Angaben zum Heimnetz, auch nicht in Tests, Beispielen und Commit-Texten. Was einmal gepusht ist, gilt als veröffentlicht.
4. **Committen:** Dateien einzeln nennen, nie `git add -A`, nie `git add -f`. Kurzer deutscher Satz ohne Präfix, was die Änderung tut, wie in `git log`.
5. **Reihenfolge:** Ändert ein älterer offener Pull Request dieselben Dateien, auf dessen Merge warten. Danach `git merge origin/main`, kein Rebase, kein Force-Push.
6. **Anlegen:** `git push -u origin <kurzname>`, dann `gh pr create --base main --title "…" --body-file <Datei im Scratchpad>` mit:
   - Anlass und `Closes #<Issue>`
   - was sich ändert, je Baustein
   - Abnahmekriterien mit dem Test, der sie belegt
   - Vertrag: verträglich oder nicht, nötige App-Version
   - was geprüft wurde und was nicht prüfbar war
7. **Warten:** Gibt es automatische Prüfungen, `gh pr checks <nr> --watch`. Rot: `gh run view <id> --log-failed`, beheben. Nach zwei erfolglosen Versuchen melden.
8. **Zusammenführen:** `gh pr merge <nr> --merge`, wenn alles zutrifft:
   - `pr-pruefer` sagt „Kann nach main“, `sicherheitspruefer` hat keinen offenen Befund
   - Tests und automatische Prüfungen sind grün, soweit es sie gibt
   - es ist der eigene Pull Request, ohne Konflikt

   Sonst beheben oder melden, was fehlt. Löst der Merge etwas aus, das nach `CLAUDE.md` eine ausdrückliche Freigabe braucht (Daten löschen, Migration im echten Bestand, Auslieferung, höheres Kostenlimit), vorher fragen.
9. **Aufräumen:** `gh pr view <nr> --json state` muss `MERGED` zeigen. Dann `git worktree remove <pfad>`, den Zweig lokal und auf GitHub löschen und im Haupt-Ordner `git pull --ff-only`, wenn dort `main` ohne fremde Änderungen liegt. Weigert sich Git, nachsehen, was noch darin liegt, nicht erzwingen.
10. **Melden:** eine Zeile mit Link und dem, was jetzt auf `main` ist.

Text ändern: `gh api -X PATCH repos/tgd1975/kolophon/pulls/<nr> -F body=@<Datei>`.
