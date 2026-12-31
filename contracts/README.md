# Vertrag

Verbindlich für `server/`, `pipeline/`, `core/`, `synology/` und `apps/`. Geändert wird hier zuerst (Skill `api-aendern`).

| Ort | Inhalt |
| --- | --- |
| `api/openapi.yaml`, `api/schema.json` | Aufrufe und ihre Körper |
| `gemeinsam.schema.json` | gemeinsame Typen und feste Werte |
| `ereignisse/ereignis.schema.json` | Änderungen aus der App |
| `ki/` | Antworten des Modells, je Datei in sich geschlossen |
| `ablage/abschluss.schema.json` | Abschlussdatei vom Server an die Pipeline |
| `tabellen/` | je Tabelle eine Datei: Schicht, Schlüssel, Spalten |
| `beispiele/` | je Schema gültige und ungültige, alle erfunden |

## Überall

- Kennungen sind UUIDs in Kleinschreibung, Zeiten ISO 8601 in UTC mit `Z`, ISBNs 13-stellig.
- Unbekanntes und Unlesbares ist `null`, Listen sind leer. Nur die KI darf statt `null` auch `""` liefern; die Pipeline macht daraus `null`.
- Anfragen sind geschlossen, Antworten dürfen wachsen. Innerhalb von `v1` wird nur ergänzt, unbekannte Felder und Werte ignoriert die App.
- Jeder Fehler hat die Form `{"fehler": {"code", "meldung", "details"}}`, auch wenn das Framework von sich aus eine andere liefert.
- Der Geräteschlüssel steht in `X-Kolophon-Geraet` und gilt für genau eine Sammlung.

## Aufnahme

1. `POST /v1/captures` legt die Aufnahme an.
2. `PUT /v1/captures/{aufnahme}/bilder/{bild}` je Bild, mit `X-Kolophon-SHA256`.
3. `POST /v1/captures/{aufnahme}/abschluss` mit Reihenfolge und Anzahl. Erst dann wird verarbeitet.

Jeder Schritt darf wiederholt werden. Nach einem Abbruch nennt `GET /v1/captures/{aufnahme}` die schon gespeicherten Bilder.

## Ablage: vom Server zur Pipeline

Alles liegt unter einer Wurzel aus der Konfiguration, je Sammlung ein Ordner. Sein Name ist wie der des Schemas im Katalog die Sammlungskennung mit `_` statt `-`.

```
<wurzel>/<schema>/bilder/<sha256>.<jpg|png|webp>    Originale und Ausschnitte
<wurzel>/<schema>/bilder/klein/<sha256>.jpg         Thumbnails, schreibt die Pipeline
<wurzel>/<schema>/bilder/gross/<sha256>.jpg
<wurzel>/<schema>/eingang/<aufnahme>.json           Abschlussdatei, schreibt der Server
<wurzel>/<schema>/ereignisse/<kennung>.json         je angenommenem Ereignis, schreibt der Server
```

Dateien entstehen als Ganzes: erst unter einem Namen mit führendem Punkt, dann umbenennen. Die Pipeline liest nur und verschiebt nichts; was sie schon kennt, erkennt sie an der Kennung.

Zurück geht es über die Tabellen. Der Server liest `technik.rueckmeldungen` und `technik.aenderungen` (Spalte `daten` ist das `daten` der Antwort), für den Verkauf die Tabellen der Schicht `gold_verkauf`, dazu aus `silber` Titel, Autoren, Standort und Rückenbild. Nummern vergibt nur die Pipeline, je Sammlung und je Tabelle streng steigend ab 1.

„technik“, „bronze“ und so weiter sind die Schicht, kein Teil des Tabellennamens: Alle Tabellen einer Sammlung liegen in ihrem einen Schema, etwa `<katalog>.probe_a.rueckmeldungen`.

## Ereignisse

Jedes hat `kennung`, `geraet`, `zeitpunkt`, `sammlung`, `art`, `daten`. Je Angabe gilt die jüngste nach `zeitpunkt`, bei Gleichstand die größere Kennung.

| `art` | `daten` |
| --- | --- |
| `ausgabe_bestaetigt` | `exemplar`, `ausgabe` |
| `angabe_korrigiert` | `exemplar`, `feld`, `wert` |
| `isbn_gescannt` | `isbn`, dazu `exemplar` oder `standort` |
| `freigegeben` | `kasten`, `boden`, `exemplare` |
| `vorgemerkt` | `exemplar` oder `bild` mit `punkt`, dazu `art_des_werts`, `grund` |
| `entscheidung_besonders` | `exemplar`, `entscheidung`, `notiz` |
| `status_geaendert` | `exemplar`, `status` |
| `standort_geaendert` | `exemplar`, `standort` |
| `ankauf_gemeldet` | `exemplar`, `angenommen` |
| `paket_zugeordnet` | `exemplar`, `paket` |

Ablehnungsgründe: `schema`, `sammlung_falsch`, `inhalt_abweichend` (Kennung schon mit anderem Inhalt), `unbekanntes_ziel`, `zweck_falsch` (etwa `vorhanden` beim Auflösen), `vorgemerkt`, `isbn_ungueltig`. Die Pipeline setzt die Sperre für vorgemerkte Bücher in jedem Fall durch, auch wenn der Server ein Ereignis angenommen hat. Ereignisse zu unbekannten Zielen überspringt sie und protokolliert das.

## Was das Programm zusätzlich prüft

- `anzahl` ist die Länge von `bilder`; alle Bilder sind da, ihre Prüfsummen stimmen.
- `sammlung` in Anfrage und Ereignis passt zum Schlüssel.
- Prüfziffer der ISBN; Status passt zum Zweck der Sammlung.
- Bei `buchruecken_finden` liegt der Rahmen im Bild (`x + breite` und `y + hoehe` höchstens 1).
- Bei `ausgabe_waehlen` ist `index` kleiner als die Länge der Liste.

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
