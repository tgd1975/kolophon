# Pilot

Mit diesem Werkzeug läuft der Pilot ohne App: Fotos vom Rechner einlesen, lesen und bestimmen lassen, von Hand
prüfen, auswerten. Gelesen und bestimmt wird in `pipeline/`; hier entsteht nichts Eigenes.

## Vorher

- Die lokale Umgebung läuft auf diesem Rechner ([lokal/README.md](../lokal/README.md)).
- Bei Mistral ein monatliches Ausgabenlimit, und der Schlüssel in einer Datei, die nur du lesen darfst:

  ```sh
  mkdir -p ~/.config/kolophon
  touch ~/.config/kolophon/mistral.env
  chmod 600 ~/.config/kolophon/mistral.env
  ```

  Die Datei dann in einem Editor öffnen und eine Zeile `MISTRAL_API_KEY=…` eintragen. Den Schlüssel nie in der
  Befehlszeile eingeben: Er bliebe in ihrem Verlauf.

## Fotografieren

- Ein Regalboden je Foto, gerade von vorn, mit der ganzen Höhe der Bücher und gut lesbar.
- Ist ein Boden zu breit, mehrere Fotos von links nach rechts, jedes mit etwa einem Drittel des vorigen.
- Bei einem Kasten die Böden von oben nach unten: B1, B2, …

## Fotos ablegen

Die Fotos kommen nach `data/pilot-fotos/` im Haupt-Ordner. `data/` geht nie ins Repository. Je Unterordner ein
Regalboden oder ein Kasten:

```
data/pilot-fotos/
  flur-1/          ein Regalboden: nur Fotos darin, von links nach rechts
    01.jpg
    02.jpg
  K01/             ein Kasten: je Boden ein Ordner, B1 ist der oberste
    B1/  01.jpg 02.jpg
    B2/  01.jpg 02.jpg
```

- Der Name des Unterordners ist die Kennung des Kastens: bis 32 Zeichen aus A-Z, a-z, 0-9, `-` und `_`, ohne
  Umlaute und Leerzeichen.
- Die Fotos werden nach dem Dateinamen geordnet, Zahlen darin als Zahlen (2 vor 10).
- Nur JPEG, PNG und WebP. HEIC wird abgelehnt: in der Kamera JPEG einstellen. Verknüpfungen werden auch
  abgelehnt.
- Deine Dateien bleiben unverändert. Gespeichert und an Mistral geschickt wird eine neu geschriebene Fassung ohne
  Ortsdaten und andere Angaben.

## Durchführen

Alle Befehle im Haupt-Ordner, in derselben Shell:

```sh
uv run --project lokal kolophon-lokal start --umgebung echt
eval "$(uv run --project lokal kolophon-lokal status --umgebung echt --env)"
```

### 1. Einlesen

```sh
uv run --project pilot kolophon-pilot einlesen data/pilot-fotos --nur-schaetzen
( set -a; . ~/.config/kolophon/mistral.env; set +a
  uv run --project pilot kolophon-pilot einlesen data/pilot-fotos )
```

Die Klammern laden den Schlüssel nur für diesen einen Befehl.

Zuerst stehen die geschätzten KI-Kosten da. Erst wenn du `ja` tippst, wird etwas geschrieben und gefragt. Die
Schätzung rechnet mit den Annahmen in `config/pilot.toml` und den Preisen in `config/ki.toml`. Dort lässt sich auch ein
eigenes Tageslimit setzen; ohne gilt das Ausgabenlimit bei Mistral.
Sie zählt immer alle Fotos im Ordner, auch schon gelesene. Am Ende steht, wie lange der Lauf gedauert hat.

Warten danach noch Fotos oder das Bestimmen (Tageslimit, Mistral oder ein Katalog nicht erreichbar) oder bricht
der Lauf ab, denselben Befehl später noch einmal. Steht im Protokoll `HTTP 402`, zuerst bei Mistral nachsehen: Das
Ausgabenlimit ist erreicht oder das Guthaben leer. Nichts wird doppelt angelegt und nichts zweimal bezahlt. Ein
Ordner, dessen Fotos sich seit dem Einlesen geändert haben, wird abgelehnt; neue Fotos kommen in einen Ordner mit
neuem Namen. Abgelehnt wird auch eine Sammlung, in der schon Aufnahmen anderer Geräte liegen.

### 2. Prüfen

```sh
uv run --project pilot kolophon-pilot vorlage
```

In `data/echt/pilot/pilot/vorlage/` liegen je Regalboden eine CSV-Datei und daneben eine Seite (`.html`) mit den
Fotos und je Buch seinem Rückenbild. Die Seite öffnet sich im Browser und braucht kein Netz. Die CSV in einem
Tabellenprogramm öffnen (Trennzeichen Strichpunkt, Zeichensatz UTF-8) und wieder als CSV speichern.

- Steht ein Rückenbild auf dem Kopf, dreht es der Haken „drehen“ daneben um.
- Blass mit dem Namen eines Bodens sind Bücher, die auf einem Foto mit drauf sind, aber auf dessen Blatt stehen.
- Ein Kasten, von dem noch Fotos warten, bekommt keine Vorlage. Wartet bei einem Buch noch das Bestimmen, sagt
  `vorlage` das dazu; besser zuerst noch einmal `einlesen`.

Bewertet wird der Titel, den das System für das Buch führt: der laut Katalog (`bestimmter_titel`), wenn es einen gibt,
sonst der am Rücken gelesene (`gelesener_titel`).
Je Zeile genau ein Kreuz (`x`):

| Spalte | Wann |
| --- | --- |
| `richtig` | Das Buch steht dort, Titel und Autor stimmen. |
| `falsch` | Das Buch steht dort, aber Titel oder Autor stimmen nicht, auch die falsche Ausgabe mit anderem Titel. |
| `erfunden` | Ein Titel, zu dem dort kein Buch gehört, etwa an einem unlesbaren Rücken dazugedichtet. |
| `übersehen` | Das Buch steht dort, hat aber keinen Titel oder fehlt ganz. |
| `nicht_werten` | Kein Buch, dasselbe Buch zweimal, oder auch für dich nicht zu erkennen. |

- Fehlt ein Buch ganz, kommt eine neue Zeile dazu: `übersehen`, `sprache` und, wenn du magst, `richtiger_titel`.
- `sprache` ist ein Kürzel wie `de`, `en`, `ru`, `fr`, `it`, `es`. Ist sie falsch oder leer, berichtigen.
- Die CSV vor dem nächsten `vorlage` schließen, sonst überschreibt das Tabellenprogramm beim Speichern die neue
  Fassung.
- Die Spalte `exemplar` und die Datei `.stand.json` neben der CSV bleiben, wie sie sind. Zusätzliche eigene Spalten
  bleiben nicht erhalten.
- Hast du in einer CSV etwas geändert, überschreibt `vorlage` sie nicht. Liefert ein neuer Lauf für den Boden etwas
  anderes, kommt die ausgefüllte Datei unverändert nach `data/echt/pilot/pilot/veraltet/`. Die neue übernimmt die
  Kreuze bei unveränderten Büchern; geänderte sind leer.

### 3. Auswerten

```sh
uv run --project pilot kolophon-pilot auswerten
```

Je Sprache: richtig, falsch, erfunden, übersehen, im Katalog gefunden und das Urteil gegen `config/schwellen.toml`,
dazu die KI-Kosten je Buch. Das Ergebnis steht auch in `data/echt/pilot/pilot/auswertung.md`. Eine Sprache mit weniger
als 20 Büchern bekommt kein Urteil; ein erfundener Titel führt auch dort zu „nicht bestanden“.

Gelesen wird je Boden genau `<boden>.csv`; andere CSV-Dateien nennt der Bericht und zählt sie nicht. Kein Urteil
gibt es, solange eine Zeile ohne Kreuz ist, ein Boden fehlt, ein Kasten wartet oder seit der letzten `vorlage` ein
Lauf etwas geändert hat.

Ein fester Teil der Böden (rund 30 %) ist **zurückgehalten**: Ihre Vorlagen liegen im Unterordner
`zurueckgehalten/`, und ohne `--endgueltig` werden sie nicht einmal gelesen. So lassen sich Prompts nicht auf sie
hin optimieren. Ausfüllen kannst du sie gleich mit; gewertet werden sie erst hier:

```sh
uv run --project pilot kolophon-pilot auswerten --endgueltig
```

Welche Böden zurückgehalten sind, steht in `data/echt/pilot/pilot/zurueckgehalten.json`.

### 4. Beenden

```sh
uv run --project lokal kolophon-lokal stop --umgebung echt
```

Die Daten bleiben.

## Kasten im Bulk-Modus vergleichen

Verglichen wird ein Kasten in zwei Aufnahmearten, jede in einer eigenen Sammlung:

| Fotoordner | Sammlung | Fotos |
| --- | --- | --- |
| `data/pilot-kasten-normal/K01/B1/` … | `pilot-kasten-normal` | die normalen Fotos dieses Kastens, wie oben |
| `data/pilot-kasten/K01/B1/` … | `pilot-kasten` | wie es die App im Bulk-Modus täte |

Für den Bulk-Modus den Kasten Boden für Boden seitlich abfahren, ohne die Kamera zu drehen, mit vielen einzelnen
Fotos, sodass jedes Buch auf zwei bis drei davon ist. Dann beide Sammlungen gleich durchlaufen, zuerst die normale:

```sh
( set -a; . ~/.config/kolophon/mistral.env; set +a
  uv run --project pilot kolophon-pilot einlesen data/pilot-kasten-normal --sammlung pilot-kasten-normal )
uv run --project pilot kolophon-pilot vorlage --sammlung pilot-kasten-normal
```

Jetzt die CSV ausfüllen, dann:

```sh
uv run --project pilot kolophon-pilot auswerten --sammlung pilot-kasten-normal --endgueltig
```

Dieselben Schritte für den Bulk-Modus, mit `data/pilot-kasten` und `--sammlung pilot-kasten`:

```sh
( set -a; . ~/.config/kolophon/mistral.env; set +a
  uv run --project pilot kolophon-pilot einlesen data/pilot-kasten --sammlung pilot-kasten )
uv run --project pilot kolophon-pilot vorlage --sammlung pilot-kasten
```

Wieder die CSV ausfüllen, dann:

```sh
uv run --project pilot kolophon-pilot auswerten --sammlung pilot-kasten --endgueltig
```

Zum Vergleich für beide Arten notieren:

- die Zeit fürs Fotografieren, vom ersten bis zum letzten Foto,
- die Dauer des Laufs, die `einlesen` am Ende nennt,
- aus den beiden Berichten die Trefferquote und die KI-Kosten.

Die Ergebnisse liegen in `data/echt/pilot/pilot_kasten_normal/` und `data/echt/pilot/pilot_kasten/`. Die normalen
Fotos werden dabei noch einmal gelesen und kosten noch einmal. Ein eigenes Tageslimit in
`config/ki.toml` gilt je Sammlung: An einem Tag können alle drei zusammen das Dreifache ausgeben.

## Optionen

| Option | Bedeutung |
| --- | --- |
| `--sammlung` | Vorgabe `pilot`; eine eigene Sammlung mit eigenem Schema |
| `--wurzel` | Wurzel der Bilder statt `KOLOPHON_BILDER`; die Ergebnisse liegen daneben unter `pilot/` |

## Tests

```sh
uv run --directory pilot pytest            # ohne Netz und ohne Dienste
uv run --directory pilot pytest -m dienste # gegen die lokale Testumgebung
```

Modell und Kataloge sind in den Tests nachgestellt, die Fotos sind der künstliche Testkasten aus `lokal/`.
