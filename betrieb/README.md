# Dauerbetrieb

Umgebung und Server laufen am eigenen Rechner als Dienste von systemd im eigenen Benutzerkonto: ohne offenes Terminal,
ohne Chat, ohne sudo. Nach dem Anmelden sind sie von selbst da. Warum so:
[Entscheidung 0019](../docs/entscheidungen/0019-dauerbetrieb-mit-benutzerdiensten.md).

Braucht alles, was die [lokale Umgebung](../lokal/README.md) braucht, dazu systemd.

## Einrichten

Vom Haupt-Ordner aus. `main` am Ursprung muss `betrieb/` schon enthalten.

```sh
# Was von Hand läuft, vorher beenden: den Server mit Strg+C, dann
uv run --project lokal kolophon-lokal stop --umgebung echt

uv run --project betrieb kolophon-betrieb einrichten
uv run --project betrieb kolophon-betrieb status
```

Beim ersten Mal dauert es einige Minuten. Läuft noch etwas von Hand, richtet `einrichten` trotzdem alles ein und sagt,
was im Weg ist. Die Dienste warten dann und übernehmen, sobald es beendet ist. Beendet wird von ihnen nichts
Fremdes. Ein zweiter Aufruf ändert nichts. Bricht er ab, einfach wiederholen.

Am Ende wartet `einrichten` bis zu 5 Minuten auf die Umgebung und sagt, ob eine Migration ansteht, samt den Befehlen.
Die Umgebung läuft dann schon. Der Server startet bei den ersten beiden Lagen erst nach diesem Schritt; fehlen Spalten,
läuft er, aber jeder Lauf der Pipeline bricht ab:

| Lage | Was zu tun ist |
| --- | --- |
| Datenbank leer, noch nie eingerichtet | `kolophon-server migrieren` |
| Migration steht an, Daten sind da | `kolophon-sicherung migrieren --ziel <Ordner>`, sichert zuerst |
| Tabellen fehlen Spalten | `kolophon-sicherung sichern`, dann `kolophon-pipeline anpassen --ausfuehren` und den Server neu starten |

Alle diese Programme aus der Kopie nehmen (`~/.local/share/kolophon/betrieb/aktuell/<baustein>/.venv/bin/…`), nicht aus
dem Arbeitsordner: Der kann auf einem anderen Stand sein. Die ausgegebenen Zeilen tun das schon. Konnte `einrichten`
nicht prüfen, sagt es später `status`, und bei leerer oder alter Datenbank der Server.

| Option von `einrichten` | Bedeutung |
| --- | --- |
| `--umgebung echt` (Vorgabe) oder `test` | Datenbestand |
| `--wurzel <Ordner>` oder `KOLOPHON_DATA` | Datenordner; Vorgabe `data/` im Haupt-Ordner |
| `--port 8000` | Port des Servers an `127.0.0.1` |
| `--name kolophon` | Name der Dienste, `<name>-umgebung` und `<name>-server` |
| `--ziel <Ordner>` oder `KOLOPHON_BETRIEB` | Programmkopie; Vorgabe `~/.local/share/<name>/betrieb` |
| `--fluechtig` | Dienste nur bis zum Neustart des Rechners, zum Ausprobieren |

Diese Angaben, dazu `KOLOPHON_CONFIG`, `KOLOPHON_CACHE`, `KOLOPHON_JAVA_HOME` und die Ports der Umgebung aus dem
Aufruf, merken sich die Dienste. Wer etwas davon ändern will: `entfernen`, dann neu `einrichten`. Wer nicht die
Vorgaben für `--name` oder `--ziel` verwendet, gibt sie auch bei den anderen Befehlen an.

## Befehle

| Befehl | Wirkung |
| --- | --- |
| `status` | je Dienst, ob er läuft und sonst warum nicht, der Stand des Programms, ob der Schlüssel für Mistral da ist und ob Tabellen und Programm zusammenpassen. Rückgabewert 0, wenn alles läuft und nichts ansteht. Dauert bei laufender Umgebung etwas, weil es die Tabellen liest |
| `aktualisieren` | holt `main` von `origin`, baut die Kopie und wechselt. Ohne diesen Befehl bleibt der Stand, wie er ist |
| `zurueck` | wechselt auf den vorigen Stand (ein zweites Mal: wieder vor) |
| `entfernen` | nimmt Dienste und Programmkopie weg. Daten und Zugangsdaten bleiben |

Jeder Wechsel beendet beide Dienste und startet sie neu. Läuft gerade ein Lauf der Pipeline, darf er Bezahltes noch
festhalten, der nächste Start holt den Rest nach. Bricht ein Wechsel ab, bringt ihn derselbe Befehl noch einmal zu
Ende; ein weiterer Wechsel, etwa auf einen noch neueren Stand, braucht danach einen eigenen Aufruf. Auch `entfernen` lässt
sich wiederholen. Liegt in einer Programmkopie ein Ordner `data/`, etwa nach einem Aufruf daraus ohne
`--wurzel`, wird er nie gelöscht, sondern gemeldet.

### Wenn eine Migration ansteht

`aktualisieren` und `zurueck` fragen mit den Programmen des anderen Stands (`kolophon-server migrationsstand`,
`kolophon-pipeline anpassen --json`, beide nur lesend), ob die Datenbank und die Tabellen dazu passen. Steht eine
Migration an, wechseln sie nicht, der alte Stand läuft weiter, und die Meldung nennt die Befehle: Server anhalten,
sichern mit [`kolophon-sicherung`](../sicherung/README.md#migration-der-datenbank) auf einen eigenen Datenträger,
ergänzen, `aktualisieren` wiederholen. Nie aus dem Arbeitsordner migrieren, solange die Dienste laufen.

Zurück auf einen Stand, der eine Spalte oder Migration noch nicht kennt, geht nicht: Er könnte die Tabellen lesen, aber
kein Lauf könnte mehr schreiben. Dann hilft nur eine Sicherung von vorher in eine leere Umgebung.

Die Frage braucht die laufende Umgebung. Lässt sie sich nicht stellen, wird nicht gewechselt. Kommt die Umgebung mit
dem installierten Stand gar nicht mehr hoch: `entfernen`, dann neu `einrichten`. Der Server startet auch dann nicht,
solange eine Migration der Datenbank aussteht, und `status` sagt es.

## Im Alltag

- **Protokolle:** `journalctl --user -u kolophon-server -u kolophon-umgebung`. Die Ausgabe der Pipeline steht in
  `~/.cache/kolophon/logs/<umgebung>/pipeline.log`, die von Spark daneben in `spark.log`.
- **Vor dem Weitergeben:** Meldungen von `status` und Protokolle durchsehen, bevor sie in ein Issue kommen. Sie nennen
  Pfade mit dem Benutzernamen und können Namen von Sammlungen enthalten.
- **Anhalten:** `systemctl --user stop kolophon-umgebung` beendet auch den Server;
  `systemctl --user start kolophon-umgebung kolophon-server` holt beide wieder, die nächste Anmeldung ebenso.
  Dauerhaft weg: `entfernen`.
- **Nicht daneben von Hand:** Solange die Dienste laufen, kein `kolophon-lokal stop` und kein `kolophon-server start`
  für dieselbe Umgebung. Vor einer [Wiederherstellung](../sicherung/README.md#im-ernstfall-den-echten-bestand-wiederherstellen)
  die Dienste anhalten.
- **Sammlungen und Geräteschlüssel** legst du wie bisher an ([`server/`](../server/README.md)), aber mit den Programmen
  der Kopie, also etwa:
  ```sh
  eval "$(uv run --project lokal kolophon-lokal status --umgebung echt --env)"
  ~/.local/share/kolophon/betrieb/aktuell/server/.venv/bin/kolophon-server \
    --konfig ~/.local/share/kolophon/betrieb/server.toml sammlung-anlegen …
  ```
- **Mistral:** Der Schlüssel steht in `~/.config/kolophon/mistral.env` (`MISTRAL_API_KEY=…`, nur für dich lesbar). Er
  wird beim Start des Servers gelesen; nach einer Änderung `systemctl --user restart kolophon-server`. Gelesen wird nur
  die Datei, nicht die Shell; beim Start werden ihre Rechte auf 0600 gesetzt. Ohne die Datei
  läuft der Server, neue Fotos bleiben ungelesen. Mit ihr holt jeder Start des Servers nach, was liegen blieb, das
  kostet wie bisher.
- **Handy:** Der Server lauscht nur an `127.0.0.1`, das Handy erreicht ihn per USB (`adb reverse tcp:8000 tcp:8000`).
  WLAN mit TLS kennt der Dauerbetrieb noch nicht.

## Wie es zusammenhängt

- `<ziel>/staende/<commit>/` ist je Stand ein kleines Git-Verzeichnis ohne Verlauf, mit `.venv` je Baustein;
  `<ziel>/aktuell` zeigt auf den laufenden. Behalten werden der laufende und der vorige.
- Die Dienstdateien liegen in `~/.config/systemd/user/` und enthalten keine Zugangsdaten. Token, Zugang zur Datenbank
  und der Schlüssel von Mistral kommen erst beim Start in die Umgebung des Prozesses.
- `<name>-umgebung` wartet auf Docker, startet die Umgebung mit `kolophon-lokal` aus der Kopie und prüft dann alle
  10 Sekunden. Fehlt dreimal hintereinander etwas, beendet er sich; systemd räumt auf und startet neu.
- `<name>-server` wartet auf die Umgebung und einen freien Port und wird dann selbst zum Server. Startet die Umgebung
  neu, startet er mit.
- Scheitert ein Start, folgt der nächste Versuch nach 10 Sekunden, dann immer später, zuletzt alle 10 Minuten. Nach
  10 ruhigen Minuten beginnt das wieder von vorne.
- Der Befehl der Pipeline kommt aus `config/server.toml` der Kopie; `<ziel>/server.toml` ersetzt darin nur `uv run …`
  durch das Programm in der Kopie und setzt das Protokoll.
- **Grenzen:** Ein Spark, das hängt, aber seinen Port offen hält, bleibt unbemerkt. Wer sich abmeldet, beendet die
  Dienste.

### Ein weiterer Dienst

1. [`units.py`](src/kolophon_betrieb/units.py): Name in `DIENSTE` (Reihenfolge des Starts) und Dienstdatei in `texte()`;
   braucht er die Umgebung, mit `PartOf`, `Wants` und `After` wie der Server.
2. [`cli.py`](src/kolophon_betrieb/cli.py): Name bei den Auswahlen von `dienst` und eigener Zweig in `_dienst`, dort
   auch in der Prüfung auf bekannte Namen.
3. Liegt sein Programm in einem anderen Baustein: Eintrag in `BAUSTEINE` in [`programm.py`](src/kolophon_betrieb/programm.py).
4. `status` zeigt ihn als „läuft“, sobald systemd ihn führt. Wartet er auf etwas, sagt er es mit
   `zustand.setze_grund`; soll mehr geprüft werden als „Prozess lebt“, ein Zweig in `status.py`.
5. Tests in `tests/test_units.py` und `tests/test_dienste.py`.

Dienstdateien, die ein älterer Stand nicht kennt, nimmt er beim Wechsel zurück selbst weg.

## Tests

```sh
uv run --directory betrieb pytest              # ohne systemd, Docker und uv
uv run --directory betrieb pytest -m dienste   # echte Dienste in eigener Umgebung, rund 10 Minuten
```

Der Test mit Diensten braucht eine gestoppte Testumgebung. Er richtet unter eigenem Namen flüchtige Dienste ein, mit
eigenem Datenordner unter `~/.cache/kolophon-betrieb-tests/`, eigenen Ports und eigenen Zugangsdaten, und räumt sie
wieder weg. Er prüft den letzten Commit, nicht ungesicherte Änderungen.
