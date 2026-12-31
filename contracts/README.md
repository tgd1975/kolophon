# Vertrag

Verbindlich für `server/`, `pipeline/`, `core/`, `synology/` und `apps/`. Geändert wird hier zuerst (Skill `api-aendern`).

| Ort | Inhalt |
| --- | --- |
| `api/openapi.yaml`, `api/schema.json` | Aufrufe und ihre Körper |
| `gemeinsam.schema.json` | gemeinsame Typen und feste Werte |
| `ereignisse/ereignis.schema.json` | Änderungen aus der App |
| `ki/` | Antworten des Modells, je Datei in sich geschlossen |
| `ablage/` | Dateien zwischen Server und Pipeline |
| `tabellen/` | je Tabelle eine Datei: Schicht, Schlüssel, Spalten |
| `beispiele/` | je Schema gültige und ungültige, alle erfunden |

## Überall

- Kennungen sind UUIDs in Kleinschreibung, Zeiten ISO 8601 in UTC mit `Z`, ISBNs 13-stellig.
- Unbekanntes und Unlesbares ist `null`, Listen sind leer. Nur die KI darf statt `null` auch `""` liefern; die Pipeline macht daraus `null`.
- Texte haben höchstens 500 Zeichen, Widmung und Notiz 2000. Längeres aus Katalogen kürzt die Pipeline, eine längere KI-Antwort ist ungültig.
- Anfragen sind geschlossen, Antworten dürfen wachsen. Innerhalb von `v1` wird nur ergänzt; die App ignoriert unbekannte Felder und Werte.

## Sicherheit

- **Geräteschlüssel** (Kopf `X-Kolophon-Geraet`): Der Server erzeugt ihn zufällig mit mindestens 128 Bit, speichert nur seinen Hash und setzt ihn nie gleich `geraet`. Er steht nie in einem Körper, in der Ablage oder im Protokoll.
- **Gerät:** `geraet` erzeugt die App. Der Server bindet es beim ersten Gebrauch an den Schlüssel; weicht es später ab: `geraet_falsch`.
- **Sammlung:** kommt immer aus dem Schlüssel. Fremdes antwortet wie Unbekanntes mit 404. Nennt ein Ereignis eine andere Sammlung: `sammlung_falsch`.
- **Grenzen:** Bytes, Pixel und Zahl der Bilder sowie die Größe eines JSON-Körpers stehen in `config/` und in `info.grenzen`. Der Server bricht schon beim Lesen ab (413). Die `maxLength` und `maxItems` der Schemas sind die äußeren Schranken.
- **Bilder:** Typ aus den ersten Bytes (sonst 415), keine Ortsdaten (422 `ortsdaten_enthalten`), Auslieferung mit `X-Content-Type-Options: nosniff`.
- **Zeit:** Liegt ein Zeitpunkt aus der App mehr als 5 Minuten in der Zukunft, lehnt der Server ab (`zeit_falsch`).
- **Fehler:** immer `{"fehler": {"code", "meldung", "details"}}`, auch wenn das Framework eine andere Form liefert. `meldung` ist ein fester Text ohne Werte aus der Anfrage.
- **Protokoll:** nie Werte oder Köpfe. Ein `ValidationError` enthält die geprüften Daten und gehört deshalb nicht hinein.

## Aufnahme

1. `POST /v1/captures` legt die Aufnahme an. Ein Nachscan eines erfassten Buchs nennt `exemplar` (nur `art: buch`); dann entsteht kein zweites Exemplar.
2. `PUT /v1/captures/{aufnahme}/bilder/{bild}` je Bild, mit `X-Kolophon-SHA256`.
3. `POST /v1/captures/{aufnahme}/abschluss` mit Reihenfolge und Anzahl. Erst dann wird verarbeitet.

Jeder Schritt darf wiederholt werden. Nach einem Abbruch nennt `GET /v1/captures/{aufnahme}` die gespeicherten Bilder.

## Übergabe zwischen Server und Pipeline

Entscheidung 0015. Je Sammlung ein Ordner unter einer Wurzel aus der Konfiguration. Er heißt wie das Schema im Katalog: die Sammlungskennung mit `_` statt `-`.

```
<wurzel>/<schema>/bilder/<sha256>.<jpg|png|webp>    Originale und Ausschnitte
<wurzel>/<schema>/bilder/klein/<sha256>.jpg         Thumbnails, schreibt die Pipeline
<wurzel>/<schema>/bilder/gross/<sha256>.jpg
<wurzel>/<schema>/eingang/<aufnahme>.json           ablage/abschluss, schreibt der Server
<wurzel>/<schema>/ereignisse/<kennung>.json         ablage/ereignis, schreibt der Server
<wurzel>/<schema>/stand.json                        ablage/stand, schreibt die Pipeline
<wurzel>/<schema>/abgelegt/                         was die Pipeline nicht verarbeiten kann
```

- **Vollständig:** Eine sichtbare Datei ist vollständig. Wie, entscheidet der Anschluss an den Speicher.
- **Lauf:** Der Server stößt nach einem Abschluss und nach angenommenen Ereignissen einen Lauf an. Läuft schon einer, folgt genau ein weiterer. Einen schnellen Weg an der Pipeline vorbei gibt es in Phase 1 nicht.
- **Fehlerhaftes:** Eine nicht verarbeitbare Datei verschiebt die Pipeline nach `abgelegt/` und läuft weiter. Sonst verschiebt und ändert sie in `eingang/` und `ereignisse/` nichts.
- **Zurück:** Der Server liest nur die Schichten `technik` und `gold_verkauf` und `stand.json`. `daten` in `rueckmeldungen` und `aenderungen` ist das `daten` der Antwort.
- **Stand:** Die Pipeline schreibt `stand.json` beim Anlegen der Sammlung und nach jedem Lauf mit Änderungen, immer zuletzt. `info` und die `stand`-Felder der Antworten kommen daraus; fehlt die Datei: 503. `datenbestand` entsteht mit der Datei und bleibt. Ist `letzte_…` kleiner als das `since` der App, beginnt sie bei 0.

## Pipeline: wiederholbar

- **Nummern** vergibt nur die Pipeline, und nur, wenn sich `daten` oder `geloescht` vom letzten Eintrag gleicher `art` und `kennung` unterscheiden.
- **Zeiten** in Silber und Gold stammen aus den Eingaben (Abschluss oder Ereignis), nie aus der Uhr.
- **Funde und Lesungen:** `buchruecken` hält nur den Fund. Lesungen stehen allein in `ki_antworten`, gefunden über Prüfsumme, Modell, Prompt-Version und Versuch. Nur eine gültige zählt; ein Fehlschlag sperrt keinen neuen Versuch.
- **Exemplare bleiben:** Ein neuer Fund gehört zu dem Exemplar, dessen früherer Fund im selben Bild sich am stärksten mit ihm überlappt, ab der Schwelle aus `config/`; je Bild und Lauf höchstens ein Fund je Exemplar. Erst sonst wird zwischen Bildern zusammengeführt oder neu angelegt. Die Kennung folgt aus dem ältesten Fund (`gefunden`). Ein neuer Prompt entfernt kein Exemplar.
- **Aufnahmen** stehen erst in `aufnahmen`, wenn alle Bilder da sind und ihre Prüfsummen stimmen.

## Ereignisse

Jedes hat `kennung`, `geraet`, `zeitpunkt`, `sammlung`, `art`, `daten`.

| `art` | `daten` |
| --- | --- |
| `ausgabe_bestaetigt` | `exemplar`, `ausgabe` |
| `angabe_korrigiert` | `exemplar`, `feld`, `wert` |
| `isbn_gescannt` | `isbn`, dazu `exemplar` oder `standort` |
| `freigegeben` | `kasten`, `boden`, `exemplare` mit je `exemplar`, `ausgabe` |
| `vorgemerkt` | `exemplar` oder `bild` mit `punkt`, dazu `art_des_werts`, `grund` |
| `entscheidung_besonders` | `exemplar`, `entscheidung`, `arten`, `notiz` |
| `status_geaendert` | `exemplar`, `status` |
| `standort_geaendert` | `exemplar`, `standort` |
| `ankauf_gemeldet` | `exemplar`, `angenommen` |
| `paket_zugeordnet` | `exemplar`, `paket` |

- **Jüngste gewinnt:** je Angabe die jüngste eines Menschen nach `zeitpunkt`, bei Gleichstand die größere Kennung. `ausgabe_bestaetigt` setzt alle Angaben der Ausgabe zu seinem Zeitpunkt; eine jüngere Korrektur gilt darüber.
- **Korrektur:** Sie gilt je Exemplar. Die Pipeline leitet dafür eine eigene Ausgabe mit `quelle: hand` ab; andere Exemplare bleiben unberührt. `isbn` auf `null` heißt: Das Buch hat keine.
- **Freigabe:** Mit `ausgabe` wirkt sie wie `ausgabe_bestaetigt` (eine Zeile in `korrekturen`, `feld: ausgabe`). Mit `null` ist das Buch gesehen und das Gelesene bestätigt, ohne eine Ausgabe zu behaupten: je nicht leerem Wert eine Zeile für `titel`, `autoren`, `verlag`, `sprache`.
- **Offene Ziele** sind kein Fehler: Der Server nimmt an, die Pipeline bewahrt das Ereignis auf und wendet es bei jedem Lauf neu an.
- **Ablehnung:** `schema`, `sammlung_falsch`, `geraet_falsch`, `zeit_falsch`, `inhalt_abweichend` (Kennung schon mit anderem Inhalt), `zweck_falsch`, `vorgemerkt`, `isbn_ungueltig`.

## Besondere Bücher und Sperre

Jeder Grund ist eine Zeile in `besondere`, mit dem `zeitpunkt` der Eingabe, aus der er folgt. Er verschwindet nie von selbst. Ein Exemplar ist **gesperrt**, solange einer seiner Gründe nicht `doch_verkaufen` trägt: in keiner ISBN-Liste, keinem Paket, ohne Verkaufsweg. **Unentschieden** ist es, solange einer gar keine Entscheidung trägt.

- `behalten`, `familie`, `archiv_bibliothek` und `antiquariat` gelten für das ganze Buch.
- `doch_verkaufen` gilt mit `arten` für Gründe dieser Arten, auch spätere; die App schickt die Arten aller angezeigten Gründe. Ohne `arten` gilt es für die Gründe mit `zeitpunkt` bis zur Entscheidung.
- Ein Grund, den `doch_verkaufen` nicht deckt, und jedes jüngere `vorgemerkt` sperren wieder.

| Stand | Status | gesperrt |
| --- | --- | --- |
| unentschieden | `zurueckgehalten` (`entnommen` bleibt) | ja |
| `behalten`, `familie`, `archiv_bibliothek` | `entnommen` | ja |
| `antiquariat` | `antiquariat` | ja |
| `doch_verkaufen` für alle Gründe | aus dem Verkaufsweg | nein |

`abgegeben` bleibt `abgegeben`, spätere Gründe wirken darauf nicht zurück. Ein jüngeres `status_geaendert` gilt über der Tabelle, hebt aber keine Sperre auf.

Der Server lehnt bei gesperrten Büchern mit `vorgemerkt` ab:

| Ereignis | unentschieden | entschieden |
| --- | --- | --- |
| `paket_zugeordnet` mit Paket, `ankauf_gemeldet`, Status `verkaufen` | ja | ja |
| Status `spenden`, `antiquariat`, `abgegeben` | ja | nein |

`entnommen` und `zurueckgehalten` sind immer erlaubt. Die Pipeline setzt die Sperre in jedem Fall durch.

**Noch nicht verarbeitet:** Der Server zählt zusätzlich angenommene `vorgemerkt`-Ereignisse, deren Kennung in `besondere` (`quelle: hand`, `ausloeser`) noch fehlt: In Listen und Paketen lässt er das Exemplar weg, in den Vorschlägen meldet er es zurückgehalten. Bei einem `bild` trifft das jedes Exemplar, dessen `verkauf.bilder` es nennt.

`vorgemerkt` mit `punkt`, an dem kein Rücken gefunden wird, sperrt alle Bücher des Bildes.

## Verkauf

- **Status:** Solange kein Mensch einen gesetzt hat, folgt er dem Verkaufsweg.
- **ISBN-Listen** enthalten nur gescannte ISBNs (`isbn_gescannt` oder Barcode einer Buchaufnahme) von Büchern mit Status `verkaufen`, nicht gesperrt und ohne gemeldetes Ankaufsergebnis.
- **Reihenfolge** von Listen und Vorschlägen: Kasten, Boden, Reihe, Position, Kennung des Exemplars; Leeres zuerst.

## Was das Programm zusätzlich prüft

- `anzahl` ist die Länge von `bilder`; alle Bilder sind da, ihre Prüfsummen stimmen.
- Zeiten sind echte Tage; die Prüfziffer der ISBN stimmt; der Status passt zum Zweck der Sammlung.
- `buchruecken_finden`: Der Rahmen liegt im Bild (`x + breite` und `y + hoehe` höchstens 1), und je Foto gibt es höchstens so viele Funde, wie `config/` erlaubt. Sonst ist die Antwort ungültig.
- `ausgabe_waehlen`: `index` ist kleiner als die Länge der Liste.
- `buch_einordnen`: Geldbeträge in `grund` und `beleg` werden gestrichen.
- Jahre außerhalb von 1000 bis 2100 aus Katalog oder KI gelten als leer.

## Tabellen

Alle Tabellen einer Sammlung liegen in ihrem einen Schema, etwa `<katalog>.probe_a.fotos`; die Schicht ist kein Teil des Namens. Bibliothekstabellen gehören nicht zum MVP.

## Benutzen

```toml
[project]
dependencies = ["kolophon-contracts"]

[tool.uv.sources]
kolophon-contracts = { path = "../contracts", editable = true }
```

```python
import kolophon_contracts as vertrag

vertrag.pruefe("api/Info", antwort)           # wirft jsonschema.ValidationError
vertrag.schema("ki/ruecken_lesen")            # für die strukturierte Ausgabe des Modells
vertrag.tabelle("fotos")["spalten"]           # für CREATE TABLE; pflicht heißt NOT NULL
```
