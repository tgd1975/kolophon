# Digitaler Zwilling

Zeigt zu jedem Buch seine ganze Geschichte und macht aus bestätigten Büchern Beispiele zum Verbessern der Erkennung.
Was ein digitaler Zwilling ist, steht im [Konzept](../docs/konzept.md#digitaler-zwilling), warum er so gebaut ist, in
[Entscheidung 0023](../docs/entscheidungen/0023-digitaler-zwilling-aus-belegen.md).

Das Werkzeug liest nur: Tabellen und Bilder der Sammlung bleiben, wie sie sind. Es fragt keine KI und keinen Katalog und
kostet nichts.

## Vorbereiten

```sh
eval "$(uv run --project lokal kolophon-lokal status --umgebung echt --env)"
```

Die Tabellen müssen von einem Stand mit dem digitalen Zwilling sein: Nach dem Aktualisieren läuft die Pipeline einmal,
dann sind sie da. Läuft gerade eine Verarbeitung, kann die Ausgabe einen Zwischenstand zeigen; dann danach noch einmal.

## Ansehen

```sh
uv run --project zwilling kolophon-zwilling ansehen --sammlung <kennung> 2>&1 | cat
```

Der Befehl nennt am Ende die Adresse der Übersicht für den Browser. Dort lässt sich nach Titel, Autor, ISBN, Platz und
Status suchen; je Buch gibt es eine Seite und dieselbe Geschichte als JSON.

| Farbe am Rand | Eintrag |
| --- | --- |
| grün | etwas von Hand: Scan, Korrektur, Bestätigung, Status |
| braun | ein neuer Stand: was das System ab da über das Buch dachte, nur das Geänderte |
| rot | ein unbrauchbarer Versuch der KI |
| gestrichelt | ein Beleg, der inzwischen zu einem anderen Buch gehört |

- **Kosten** sind die der Fragen zu diesem Buch. Das Finden der Rücken zählt nicht dazu: Es gilt für das ganze Foto.
- **Ältere Einträge** sind lückenhaft. Was die KI vor dem Mitschreiben überlegte, ist nicht erhalten, und bei einem Stand
  aus dieser Zeit steht nur, aus welcher Zeit sein jüngster Beleg war.

## Trainingsdaten

```sh
uv run --project zwilling kolophon-zwilling trainingsdaten --sammlung <kennung> 2>&1 | cat
```

Schreibt je Aufgabe eine Datei (`ruecken_lesen.jsonl`, `seite_lesen.jsonl`, `ausgabe_waehlen.jsonl`,
`buchruecken_finden.jsonl`) und die Bilder nach `bilder/`. Trainiert wird nichts.

| Feld | Bedeutung |
| --- | --- |
| `bild` oder `text` | die Frage, so wie die KI sie bekam |
| `richtig` | die richtige Antwort in der Form der Aufgabe (`contracts/ki/`) |
| `gelesen` | `true`: So hat die KI auch einmal geantwortet. `false`: `richtig` nennt nur das Werk, und vielleicht ist es auf dem Bild gar nicht zu lesen. Zum Lernen nur mit Prüfung von Hand, sonst lernt ein Modell zu raten |
| `falsch` | was die KI sonst antwortete, auch Unbrauchbares |
| `herkunft` | `mensch`, `scan` oder `katalog`: worauf `richtig` beruht. Beim Finden steht sie je Rahmen; leer heißt, dass niemand das Buch darin bestätigt hat |
| `teil` | `lernen` oder `pruefen` |

- **Was als richtig gilt:** ein Mensch hat Titel oder Ausgabe bestätigt, der Strichcode passt zur Ausgabe, oder Lesung und
  Katalog nennen unabhängig voneinander denselben Titel und Autor. Bei `ausgabe_waehlen` zählen nur Mensch und Scan: Die
  Ausgabe aus dem Katalog hat sonst die KI selbst gewählt.
- **Aufteilung:** nach Werk, mit dem Anteil aus `config/zwilling.toml`, immer gleich. Beim Finden nach Kasten, weil ein Foto
  viele Werke zeigt. Was auf einem zurückgehaltenen Boden des Pilots stand, ist immer im Prüfteil.
- **Grenzen:** Rahmen stammen immer von der KI; übersehene Bücher stehen nirgends. Verschiedene Schreibweisen eines Werks,
  etwa Original und Übersetzung, zählen als zwei Werke.
- **Vor einem Training** die Bedingungen des Anbieters noch einmal lesen (Konzept, „Lernen aus den Zwillingen“).

## Wohin geschrieben wird

Neben den Ordner der Bilder: `zwillinge/<sammlung>` und `trainingsdaten/<sammlung>`, mit `--ziel` anderswohin. Jeder
Aufruf ersetzt seinen eigenen Ordner ganz. Liegt im Ziel etwas anderes, liegt es bei den Bildern oder dort, wo Git es
sieht, bricht der Befehl ab.

Die Ordner zeigen den ganzen Bestand samt Räumen. Sie sind nur für den Besitzer lesbar, und weder sie noch die
Trainingsdaten gehören ins Repository oder zu einem Dienst im Netz. In der Sicherung sind sie nicht: Sie lassen sich
jederzeit neu schreiben.

## Tests

```sh
uv run --directory zwilling pytest 2>&1 | cat             # ohne Netz und ohne Dienste
uv run --directory zwilling pytest -m dienste 2>&1 | cat  # gegen die lokale Testumgebung
```
