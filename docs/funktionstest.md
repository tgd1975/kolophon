# Funktionstest: von Phase 1 zu Phase 2

Phase 2 beginnt erst, wenn alles aus [Konzept, „Funktionstest als Übergang“](konzept.md) stimmt. Geprüft wird in zwei
Schritten: zuerst ohne Handy und ohne Kosten, dann mit deinem Handy an deinem Regal. Die Trefferquote misst der
[Pilot](../pilot/README.md), nicht dieser Test.

Alle Befehle im Ordner des Repositories, außer wo etwas anderes steht. Was „nur mit Handy“ heißt, ist noch nie
ausgeführt worden.

## 1. Ohne Handy

```sh
uv run --project lokal kolophon-lokal stop   # die Testumgebung muss gestoppt sein
uv run --project server --frozen python -m kolophon_lokal.funktionstest
```

Ein künstlicher Kasten läuft über den echten Server, echtes Spark, Unity Catalog und PostgreSQL bis zur ISBN-Liste,
samt Netzausfall, Neustarts, Vormerkung, zweitem Lauf, Sicherung und Wiederherstellung. Modell und Buchkataloge sind
nachgestellt: Es kostet nichts und geht nichts ins Netz. Am Ende steht je Kriterium „bestanden“ oder „nicht
bestanden“. Der echte Bestand (`echt`) wird nicht angefasst.

Die Daten liegen unter `~/.cache/kolophon/funktionstest/` und verschwinden nach einem erfolgreichen Lauf. Sonst
bleiben sie mit `server.log`, `pipeline.log` und `befehle.log` zum Nachsehen liegen (`--behalten` auch bei Erfolg).

## 2. Mit Handy und Regal

### Voraussetzungen

- Die lokale Umgebung ([lokal/README.md](../lokal/README.md)) und `gpg`.
- Ein Android-Handy mit USB-Debugging und ein USB-Kabel; zum Bauen Java 17 und das Android-SDK
  ([apps/README.md](../apps/README.md)).
- Der Schlüssel von Mistral in `~/.config/kolophon/mistral.env` und ein monatliches Ausgabenlimit bei Mistral
  ([pilot/README.md](../pilot/README.md#vorher)).

**Kosten:** nach den Annahmen im [Konzept](konzept.md) 1 bis 1,5 US-Cent je Buch, bei einem ganzen Kasten wegen der
Überlappung der Fotos etwa das Zwei- bis Dreifache; für diesen Test also wenige Dollar. Die Buchkataloge sind frei.
Die Grenze ist das Ausgabenlimit, das du bei Mistral eingestellt hast.

### Testdaten von den echten trennen

Der Test läuft in der Umgebung `test` mit **eigenem Datenordner** `~/kolophon-funktionstest` und der Sammlung
`funktionstest`. Nie `--umgebung echt` angeben: Dann bleibt der echte Bestand unberührt. Wegen des Arbeitsspeichers
`echt` währenddessen besser stoppen.

Die Ordner dieses Tests enthalten deine Fotos unverschlüsselt; am Schluss [räumst du sie weg](#aufräumen).

### Am Rechner starten

In einem neuen Terminal, damit keine Variablen von früher (etwa von `echt`) mitgehen:

```sh
uv run --project lokal kolophon-lokal stop
uv run --project lokal kolophon-lokal start --wurzel ~/kolophon-funktionstest
eval "$(uv run --project lokal kolophon-lokal status --wurzel ~/kolophon-funktionstest --env)"
echo "$KOLOPHON_KATALOG"   # muss kolophon_test sein, sonst nicht weitermachen
# Damit die Ausgabe der Pipeline erhalten bleibt (sonst verwirft sie der Server):
sed "s|^# protokoll = .*|protokoll = \"$HOME/kolophon-funktionstest/pipeline.log\"|" config/server.toml \
  > ~/kolophon-funktionstest/server.toml
export KOLOPHON_SERVER_KONFIG=~/kolophon-funktionstest/server.toml
uv run --project server kolophon-server migrieren
uv run --project server kolophon-server sammlung-anlegen funktionstest --name "Funktionstest" --zweck aufloesen
uv run --project server kolophon-server schluessel-erzeugen funktionstest --name "Testhandy"
( set -a; . ~/.config/kolophon/mistral.env; set +a
  uv run --project server kolophon-server start --anmeldung geraeteschluessel )
```

Den Geräteschlüssel zeigt `schluessel-erzeugen` nur einmal. Der Server bleibt in diesem Terminal; Strg+C beendet ihn.

### App bauen und verbinden

In einem zweiten Terminal, in `apps/`:

```sh
./gradlew :erfassung:assembleDebug
adb install -r erfassung/build/outputs/apk/debug/erfassung-debug.apk   # nur mit Handy
adb reverse tcp:8000 tcp:8000                                           # nur mit Handy
```

Nur mit Handy: in der App unter „Einrichtung“ die Adresse `http://127.0.0.1:8000` und den Geräteschlüssel eintragen,
„Verbinden“. Sehen musst du „Verbunden“, die Sammlung „Funktionstest (funktionstest)“ und „Zweck: auflösen“.

### Aufnehmen (nur mit Handy)

Zuerst den Standort setzen: „Von Hand“, Kasten `K01`, Boden `B1`. Nach dem Senden liest die Pipeline; das dauert je
nach Menge einige Minuten. Dann meldet die App „neue Rückmeldungen“.

| Was du tust | Was du sehen musst |
| --- | --- |
| **Ein Boden:** „Regalfoto“, ein Foto | „Alles gesendet“. Danach unter „Verkauf“ → „Vorschläge“ je Buch Titel und Weg, beim Antippen das Rückenbild. Unlesbare Rücken bleiben ohne Titel, kein Titel ist erfunden |
| **Ein Kasten:** Standort `K02` ohne Boden, „Ganzer Kasten“, Boden für Boden von oben, „Nächster Boden“, „Kasten abschließen“ | Unter „Posteingang“ → „Gelesen“, Karte „Kasten K02“: alle Bücher in der Reihenfolge im Regal, keines doppelt an den Überlappungen der Fotos |
| **Ein einzelnes Buch** mit Barcode, das auf keinem der anderen Fotos ist: „Einzelnes Buch“, Vorderseite, Rückseite, Impressum, „Buch fertig“ | Genau dieses Buch mit der richtigen Ausgabe und ISBN |
| **Ein vorgemerktes Buch:** bei einem Buch „Vormerken“ oder im Foto „Im Foto vormerken“, danach trotzdem seine ISBN scannen (wie unten, vom Buch aus) | Es steht unter „Besondere“, in **keiner** ISBN-Liste und keinem Paket |
| **ISBN scannen:** drei bis fünf Bücher aus den Aufnahmen: je das Buch antippen, dort unter „Bearbeiten“ „ISBN scannen“ | Unter „ISBN-Listen“ stehen genau die gescannten und das einzelne Buch mit Barcode, ohne das vorgemerkte |
| **Korrektur:** bei einem falschen oder beliebigen Titel „Korrigieren“ | Die App zeigt deinen Titel |

Zum Scannen nicht den großen Knopf „ISBN scannen“ auf der Startseite nehmen: Steht das Buch
laut Bestand woanders, legt er am aktiven Standort ein zweites an. War das erste vorgemerkt, steht dann auch das
zweite unter „Besondere“.

### Stören (nur mit Handy)

| Was du tust | Was du sehen musst |
| --- | --- |
| Beim Senden eines Kastens das Kabel ziehen, später anstecken und `adb reverse tcp:8000 tcp:8000` wiederholen | „Alles gesendet“, so viele Fotos wie aufgenommen, keines doppelt |
| Beim Senden den Server mit Strg+C beenden, denselben Befehl noch einmal | Dasselbe |
| Das Handy neu starten, solange etwas wartet, danach `adb reverse tcp:8000 tcp:8000` wiederholen | Die Aufnahme ist noch da und geht danach hinaus |
| Den Server noch einmal neu starten, ohne etwas zu ändern | Gleich viele Bücher und Listen, deine Korrektur bleibt. In `pipeline.log` endet der Lauf ohne Fehler |

### Sichern und in eine leere Umgebung einspielen

Warte, bis die App „Alles gesendet“ zeigt. Den Server mit Strg+C beenden, dann im ersten Terminal. Das Passwort fragt
das Werkzeug.

```sh
mkdir -p ~/kolophon-funktionstest-sicherung
uv run --project sicherung kolophon-sicherung sichern funktionstest --ziel ~/kolophon-funktionstest-sicherung
uv run --project lokal kolophon-lokal stop --wurzel ~/kolophon-funktionstest
uv run --project lokal kolophon-lokal start --wurzel ~/kolophon-funktionstest-neu
eval "$(uv run --project lokal kolophon-lokal status --wurzel ~/kolophon-funktionstest-neu --env)"
echo "$KOLOPHON_KATALOG"   # muss kolophon_test sein, sonst nicht weitermachen
uv run --project sicherung kolophon-sicherung wiederherstellen ~/kolophon-funktionstest-sicherung/*.sicherung.gpg
uv run --project server kolophon-server schluessel-erzeugen funktionstest --name "Testhandy neu"
unset KOLOPHON_SERVER_KONFIG
uv run --project server kolophon-server start --anmeldung geraeteschluessel
```

Die App kennt noch den alten Stand. Darum in einem zweiten Terminal ihre Daten löschen, dann neu verbinden. Das
löscht alles in der App, auch eine andere Verbindung und Ungesendetes:

```sh
adb shell pm clear io.github.tgd1975.kolophon.erfassung   # nur mit Handy
```

Nur mit Handy: unter „Einrichtung“ dieselbe Adresse und den neuen Schlüssel eintragen. Sehen musst du dieselben Bücher,
dieselben ISBN-Listen, dieselben besonderen Bücher und deine Korrektur. Der Server braucht dafür keinen Schlüssel von
Mistral.

### Aufräumen

Erst wenn nichts mehr abweicht. Den Server mit Strg+C beenden, dann:

```sh
uv run --project lokal kolophon-lokal stop --wurzel ~/kolophon-funktionstest-neu
rm -r ~/kolophon-funktionstest ~/kolophon-funktionstest-neu ~/kolophon-funktionstest-sicherung
```

### Wenn etwas abweicht

- **App:** Die „Warteschlange“ nennt den Grund, abgelehnte Eingaben stehen dort und in der Zeile oben.
- **Server:** Das Terminal zeigt je Aufruf Route und Status, keine Werte.
- **Pipeline:** `~/kolophon-funktionstest/pipeline.log`. `HTTP 402` heißt: bei Mistral ist das Ausgabenlimit erreicht
  oder das Guthaben leer. Dort nachsehen, dann den Server neu starten: Der nächste Lauf fragt weiter.
- Nichts löschen und nichts von Hand ändern. Aufschreiben, was wo anders war als oben, und als Issue melden. Titel,
  ISBNs und Fotos aus deinem Regal gehören nicht ins Issue.

Solange ein Punkt abweicht, beginnt Phase 2 nicht.
