# Pipeline

Macht aus den Aufnahmen und Ereignissen einer Sammlung Bronze und Silber und die Einträge für die Apps. Lokal wie in
Databricks derselbe Code, nur über Spark Connect. Vertrag: [contracts/README.md](../contracts/README.md), Fachlogik:
`core/`.

## Ein Lauf

```sh
uv run --project lokal kolophon-lokal start
eval "$(uv run --project lokal kolophon-lokal status --env)"
uv run --project pipeline kolophon-pipeline lauf --sammlung <kennung> --zweck aufloesen
```

| Option | Bedeutung |
| --- | --- |
| `--sammlung`, `--zweck` | Pflicht; `aufloesen` oder `bibliothek` |
| `--schema` | Vorgabe und einzig erlaubter Wert: die Kennung mit `_` statt `-` |
| `--wurzel` | Wurzel der Bilder, sonst `KOLOPHON_BILDER` |
| `--neu-lesen` | mit aktuellem Prompt und Modell neu fragen, auch Gelesenes. Kostet |

Der Server ruft das auf, mit dem Befehl aus `config/server.toml`, `[pipeline]`, im Ordner des Repositories. Er
braucht dafür nichts weiter als seine eigene Umgebung.

Aus der Umgebung kommen `SPARK_REMOTE`, `KOLOPHON_KATALOG`, `MISTRAL_API_KEY` (Name in `config/ki.toml`) und, wenn
nötig, `KOLOPHON_REGELN` und `KOLOPHON_PROMPTS`. Ohne Schlüssel wartet, was das Modell bräuchte.

Exit 0: durchgelaufen, auch wenn Fotos noch warten (dann steht der Grund in `auftraege` und im Posteingang). Exit 1:
abgebrochen, 2: falscher Aufruf. Das Protokoll nennt Kennungen, Codes und Stellen im Programm, nie Werte. Je Sammlung
läuft auf einem Rechner nur ein Lauf, ein zweiter wartet (Sperrdatei `.lauf.lock` im Ordner der Sammlung). Die Sperre
hält der Python-Prozess: Bricht der Server `uv` nach seiner Zeitgrenze ab, läuft kein zweiter Lauf daneben. Liegt dort
die Marke `.wiederherstellung-laeuft` einer abgebrochenen Wiederherstellung ([`sicherung/`](../sicherung/README.md)),
läuft nichts.

## Schritte

In dieser Reihenfolge, jeder wiederholbar:

| Schritt | Ergebnis |
| --- | --- |
| `eingang`, `ereignisse` | `aufnahmen`, `fotos`, `buchseiten`, `ereignisse` |
| `finden`, `lesen`, `seiten` | `ki_antworten`, `buchruecken` und die Ausschnitte |
| `bestimmen` | `katalogantworten`; das Modell wählt nur aus den Treffern. Hier entsteht der Bestand des Laufs |
| `silber` | `exemplare`, `ausgaben`, `vorschlaege`, `korrekturen`, `standorte`, `statusverlauf` |
| `gold_verkauf` | noch leer (#8), deshalb steht noch nichts in `verarbeitet` |
| `auftraege`, `rueckmeldungen`, `aenderungen`, `thumbnails`, `stand` | Stand je Foto, nummerierte Einträge, kleine Bilder, `stand.json` zuletzt |

`stand.json` nennt den Beginn des letzten Laufs, der etwas übernommen oder geändert hat.

Silber wird aus Bronze neu gerechnet; dafür geht kein Aufruf hinaus. Eine gespeicherte Antwort gilt weiter, auch nach
einem neuen Prompt, bis `--neu-lesen` sie ersetzt. Was ein Mensch bestätigt hat, bleibt.

Ein Scan am Regal nennt nur ISBN und Standort; `core` ordnet ihn zu. Die Zuordnung steht als Zeile `isbn_gescannt` in
`korrekturen` und gilt in späteren Läufen weiter. Solange am Standort eine Aufnahme oder eine Katalogabfrage aussteht,
bleibt ein Scan offen, der zu keinem Buch dort passt.

## Kosten

`config/ki.toml` nennt Modell, Preise und Tageslimit. Vor jedem Aufruf wird der teuerste Fall dazugerechnet; passt er
nicht mehr, wartet der Rest bis zum nächsten Tag (UTC). Das Limit gilt je Sammlung.

Lehnt das Modell eine Anfrage ab, bevor es mit diesem Modell und Prompt je eine brauchbare Antwort gab, wartet diese
Eingabe und die nächste wird gefragt. Sind es zwei verschiedene (`abgelehnte_eingaben_bis_halt`), liegt es vermutlich
an der Form: Die Aufgabe wartet bis zum nächsten Lauf und nichts wird aufgegeben. Danach zählt eine Ablehnung wie jede
unbrauchbare Antwort. Bilder und Ausschnitte, die zuletzt ohne Antwort blieben, fragt der nächste Lauf erst nach den
anderen. Weiterleitungen folgt der Aufruf nie.

## Kataloge

DNB, BnF und Open Library (`config/kataloge.toml`). SBN fehlt: Dort ist nur Z39.50 dokumentiert. Scheitert eine
Abfrage, wird sie höchstens `versuche_je_tag` Mal am Tag wiederholt, bis sie beantwortet ist.

## Tests

```sh
uv run --directory pipeline pytest            # ohne Netz und ohne Dienste
uv run --directory pipeline pytest -m dienste # gegen die lokale Testumgebung
```

Modell und Kataloge sind in den Tests nachgestellt (`tests/nachgestellt.py`), die Fotos sind der künstliche Testkasten
aus `lokal/`.
