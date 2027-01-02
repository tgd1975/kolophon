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
Status suchen; je Buch gibt es eine Seite und dieselbe Geschichte als JSON. Bei jeder Frage an
die KI ist der Prompt verlinkt, den sie damals bekam.

| Farbe am Rand | Eintrag |
| --- | --- |
| grün | etwas von Hand: Scan, Korrektur, Bestätigung, Status |
| braun | ein neuer Stand: was das System ab da über das Buch dachte, nur das Geänderte |
| rot | ein unbrauchbarer Versuch der KI |
| gestrichelt | ein Beleg, der inzwischen zu einem anderen Buch gehört |

- **Zahlen:** Was inzwischen zu einem anderen Buch gehört, zählt nur dort.
- **Kosten** sind die der Fragen zu diesem Buch. Das Finden der Rücken zählt nicht dazu: Es gilt für das ganze Foto.
- **Ältere Einträge** sind lückenhaft. Was die KI vor dem Mitschreiben überlegte, ist nicht erhalten, und bei einem Stand
  aus dieser Zeit steht nur, bis wann seine Belege reichen. Er steht nach den Fragen, auf denen er beruhen muss.

## Trainingsdaten

```sh
uv run --project zwilling kolophon-zwilling trainingsdaten --sammlung <kennung> 2>&1 | cat
```

Schreibt je Aufgabe eine Datei (`ruecken_lesen.jsonl`, `seite_lesen.jsonl`, `ausgabe_waehlen.jsonl`,
`buchruecken_finden.jsonl`) und die Bilder nach `bilder/`. Trainiert wird nichts.

| Feld | Bedeutung |
| --- | --- |
| `bild` oder `text` | die Frage, so wie die KI sie bekam |
| `richtig` | nur, was geprüft ist: beim Lesen Titel und Autor, bei der Wahl der Platz in der Liste, beim Finden die Rahmen. Der Autor fehlt, wenn ihn niemand bestätigt oder die KI ihn nicht gelesen hat |
| `lesung` | beim Lesen und Wählen die ganze Antwort der KI, wenn jedes Wort in Titel und Autor belegt ist, in der Form der Aufgabe (`contracts/ki/`). Ihre übrigen Felder, etwa Verlag und Sprache, hat niemand geprüft. Leer: So hat die KI nie geantwortet, und vielleicht ist es auf dem Bild gar nicht zu lesen. Zum Lernen dann nur mit Prüfung von Hand, sonst lernt ein Modell zu raten |
| `falsch` | was die KI sonst antwortete, auch Unbrauchbares. Nicht hier steht, was unklar ist: dasselbe Werk, aber mit einem Wort in Titel oder Autor, das die Bestätigung nicht kennt |
| `herkunft` | `mensch`, `scan`, `freigabe` oder `katalog`, das Sicherste zuerst: worauf `richtig` beruht. Beim Finden eine Liste, je Rahmen in `richtig` ein Eintrag; leer heißt, dass niemand das Buch darin bestätigt hat |
| `teil` | `lernen` oder `pruefen` |

- **Was als richtig gilt:** ein Mensch hat Titel oder Ausgabe bestätigt, der Strichcode passt zur Ausgabe, oder der Katalog
  kennt das gelesene Werk mit demselben Titel und Autor und die Erkennung gilt als sicher. Eine Freigabe zählt eigens:
  Sie bestätigt einen ganzen Boden auf einmal, und vielleicht hat niemand jedes Buch einzeln angesehen.
- **Wahl der Ausgabe:** Dafür zählen nur Mensch und Scan, sonst hat die Ausgabe die KI selbst gewählt. Fragte die
  Pipeline nach einem falsch gelesenen Titel, gibt es dazu kein Beispiel.
- **Aufteilung:** nach Werk, mit dem Anteil aus `config/zwilling.toml`, immer gleich. Beim Finden nach Kasten, weil ein Foto
  viele Werke zeigt. Was auf einem zurückgehaltenen Boden des Pilots stand, ist immer im Prüfteil;
  der Befehl sagt, wie viele Böden das sind.
- **Grenzen:** Rahmen stammen immer von der KI, und zwar aus ihrer jüngsten Antwort zum Foto;
  übersehene Bücher stehen nirgends. Verschiedene Schreibweisen eines Werks,
  etwa Original und Übersetzung, zählen als zwei Werke.
- **Vor einem Training** die Bedingungen des Anbieters noch einmal lesen (Konzept, „Lernen aus den Zwillingen“).

## Wohin geschrieben wird

Neben den Ordner der Bilder: `zwillinge/<sammlung>` und `trainingsdaten/<sammlung>`, mit `--ziel` anderswohin. Jeder
Aufruf ersetzt seinen eigenen Ordner ganz. Liegt im Ziel etwas anderes, auch die Ausgabe des anderen Befehls oder einer
anderen Sammlung, liegt es bei den Bildern oder dort, wo Git es sieht, bricht der Befehl ab. Nach einem harten Abbruch
kann daneben ein Ordner `.<sammlung>.…` liegen bleiben; der nächste Aufruf nennt ihn, löschen kann man ihn von Hand.

Bei einem unerwarteten Fehler steht nur da, was für einer es war und wo. Mit `--stapel` kommt die ganze Meldung; sie
kann Titel zeigen und gehört dann in kein Issue.

Die Ordner zeigen den ganzen Bestand samt Räumen. Sie sind nur für den Besitzer lesbar, und weder sie noch die
Trainingsdaten gehören ins Repository oder zu einem Dienst im Netz. In der Sicherung sind sie nicht: Sie lassen sich
jederzeit neu schreiben.

## Tests

```sh
uv run --directory zwilling pytest 2>&1 | cat             # ohne Netz und ohne Dienste
uv run --directory zwilling pytest -m dienste 2>&1 | cat  # gegen die lokale Testumgebung
```
