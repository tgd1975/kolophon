# Pilot

Mit diesem Werkzeug läuft der Pilot ohne App: Fotos vom Rechner einlesen, lesen und bestimmen lassen, von Hand
prüfen, auswerten. Gelesen und bestimmt wird in `pipeline/`; hier entsteht nichts Eigenes.

## Vorher

- Die lokale Umgebung läuft auf diesem Rechner ([lokal/README.md](../lokal/README.md)).
- Ein Mistral-Schlüssel mit Ausgabenlimit steht in `~/.config/kolophon/secrets.env` als `MISTRAL_API_KEY=…`.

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
- Nur JPEG, PNG und WebP. HEIC wird abgelehnt: in der Kamera JPEG einstellen.
- Deine Dateien bleiben unverändert. Gespeichert und an Mistral geschickt wird eine neu geschriebene Fassung ohne
  Ortsdaten und andere Angaben.

## Durchführen

Alle Befehle im Haupt-Ordner, in derselben Shell:

```sh
uv run --project lokal kolophon-lokal start --umgebung echt
eval "$(uv run --project lokal kolophon-lokal status --umgebung echt --env)"
set -a; . ~/.config/kolophon/secrets.env; set +a
```

### 1. Einlesen

```sh
uv run --project pilot kolophon-pilot einlesen data/pilot-fotos --nur-schaetzen
uv run --project pilot kolophon-pilot einlesen data/pilot-fotos
```

Zuerst stehen die geschätzten KI-Kosten da. Erst wenn du `ja` tippst, wird etwas geschrieben und gefragt. Die
Schätzung rechnet mit den Annahmen in `config/pilot.toml` und den Preisen und dem Tageslimit in `config/ki.toml`.

Warten danach noch Fotos (Tageslimit, Mistral nicht erreichbar) oder bricht der Lauf ab, denselben Befehl später
noch einmal. Nichts wird doppelt angelegt und nichts zweimal bezahlt. Ein Ordner, dessen Fotos sich seit dem
Einlesen geändert haben, wird abgelehnt; neue Fotos kommen in einen Ordner mit neuem Namen.

### 2. Prüfen

```sh
uv run --project pilot kolophon-pilot vorlage
```

In `data/echt/pilot/pilot/vorlage/` liegen je Regalboden eine CSV-Datei und daneben eine Seite (`.html`) mit den
Fotos und je Buch seinem Rückenbild. Die Seite öffnet sich im Browser und braucht kein Netz. Die CSV in einem
Tabellenprogramm öffnen (Trennzeichen Strichpunkt, Zeichensatz UTF-8) und wieder als CSV speichern.

Bewertet wird der Titel, den das System für das Buch führt: der bestimmte, wenn es einen gibt, sonst der gelesene.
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
- Hast du in einer CSV etwas geändert, überschreibt `vorlage` sie nicht mehr.

### 3. Auswerten

```sh
uv run --project pilot kolophon-pilot auswerten
```

Je Sprache: richtig, falsch, erfunden, übersehen, bestimmt und das Urteil gegen `config/schwellen.toml`, dazu die
KI-Kosten je Buch. Das Ergebnis steht auch in `data/echt/pilot/pilot/auswertung.md`. Eine Sprache mit weniger als
20 Büchern bekommt kein Urteil.

Ein fester Teil der Böden (rund 30 %) ist **zurückgehalten**: Ihre Vorlagen liegen im Unterordner
`zurueckgehalten/`, und ohne `--endgueltig` werden sie nicht einmal gelesen. So lassen sich Prompts nicht auf sie
hin optimieren. Ausfüllen kannst du sie gleich mit; gewertet werden sie erst hier:

```sh
uv run --project pilot kolophon-pilot auswerten --endgueltig
```

Welche Böden zurückgehalten sind, steht in `data/echt/pilot/pilot/zurueckgehalten.json`.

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
