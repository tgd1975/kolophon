# Server

API für Erfassung und Verkauf nach [`contracts/`](../contracts/README.md). FastAPI; eigene Daten (Sammlungen,
Schlüssel, Aufnahmen, Ereignisse) in PostgreSQL, Bilder und Übergabedateien in Ordnern je Sammlung, Tabellen der
Pipeline über Spark Connect. Die Sperre bei besonderen Büchern kommt aus [`core/`](../core/).

## Starten

Vom Repository aus, mit der [lokalen Umgebung](../lokal/README.md):

```sh
uv run --project lokal kolophon-lokal start
eval "$(uv run --project lokal kolophon-lokal status --env)"

uv run --project server kolophon-server migrieren
uv run --project server kolophon-server sammlung-anlegen probe --name "Probe" --zweck aufloesen
uv run --project server kolophon-server schluessel-erzeugen probe --name "Testhandy"
uv run --project server kolophon-server start --anmeldung geraeteschluessel
```

Der Server lauscht dann auf `http://127.0.0.1:8000` (anderer Port: `--port`).

Dauerhaft und ohne offenes Terminal läuft er als Dienst: [`betrieb/`](../betrieb/README.md).

- Ohne `--anmeldung` (oder `KOLOPHON_ANMELDUNG`) startet nichts. Bisher gibt es nur `geraeteschluessel`.
- Eine andere Adresse als der eigene Rechner geht nur mit `--adresse`, `--tls-zertifikat` und `--tls-schluessel`.
- Solange die Pipeline für eine Sammlung nie gelaufen ist, fehlt `stand.json`: `info`, `results`, `changes` und die
  Verkaufsaufrufe antworten 503. Aufnahmen und Ereignisse nimmt der Server trotzdem an.
- Den Befehl der Pipeline nennt `config/server.toml` (`uv run --project pipeline … kolophon-pipeline lauf …`). Er
  läuft im Ordner des Repositories und erbt die Umgebung des Servers, also `SPARK_REMOTE` und, für die KI,
  `MISTRAL_API_KEY`. Scheitert ein Lauf, legt `sammlung-anlegen` die Sammlung trotzdem an und sagt das; der Server
  protokolliert jeden gescheiterten Lauf. Ein `protokoll` unter `/tmp` verträgt sich nicht mit `uv` als Snap.

## Verwalten

| Befehl | Wirkung |
| --- | --- |
| `migrieren` | Datenbank auf den Stand des Programms bringen; ein zweiter Lauf ändert nichts. Liegen Aufnahmen oder Ereignisse vor, verweigert er eine anstehende Migration: [`kolophon-sicherung migrieren`](../sicherung/README.md#migration-der-datenbank) sichert vorher |
| `migrationsstand` | nur lesen, als JSON: anstehende Migrationen (`offen`), solche, die dieses Programm nicht kennt (`zu_neu`), die `sammlungen` und ob `daten` da sind. Für [`betrieb/`](../betrieb/README.md) vor einem Wechsel des Stands |
| `sammlung-anlegen <kennung> --name … --zweck aufloesen\|bibliothek` | Sammlung samt Ordnern anlegen, dann ein Lauf der Pipeline |
| `schluessel-erzeugen <sammlung> --name …` | neuer Geräteschlüssel, im Klartext nur dieses eine Mal |
| `schluessel-liste [<sammlung>]` | Kennungen, ohne die Schlüssel |
| `schluessel-sperren <kennung>` | sperrt genau diesen Schlüssel |

Ein Schlüssel gilt für eine Sammlung und bindet sich beim ersten Gebrauch an das Gerät.

## Konfiguration

| Ort | Inhalt |
| --- | --- |
| `config/server.toml` (`--konfig`, `KOLOPHON_SERVER_KONFIG`) | Anzeigename des Backends, Mindestversion der App, Pfadvorsatz, freier Platz, gleichzeitige Uploads, Fristen, Befehl, Zeitgrenze und Protokoll der Pipeline |
| `config/grenzen.toml` (`--grenzen`) | Höchstwerte für Uploads |
| `KOLOPHON_BILDER` (`--bilder`), `KOLOPHON_KATALOG` (`--katalog`) | Wurzel der Ordner, Katalog der Tabellen |
| `PGHOST` und die anderen `PG…`, `SPARK_REMOTE`, `SPARK_CONNECT_AUTHENTICATE_TOKEN` | Verbindungen |

Eigene Werte wie Pfade deiner Umgebung gehören nicht ins Repository: Kopiere `config/server.toml` an einen Ort
außerhalb und nenne ihn in `KOLOPHON_SERVER_KONFIG`. Zertifikat und Schlüssel für TLS liegen ebenfalls außerhalb.

## Was du wissen solltest

- **Protokoll:** je Aufruf Methode, Vorlage der Route, Status und Dauer. Nie Werte, Köpfe, Schlüssel oder
  Fehlermeldungen; unerwartete Fehler stehen mit Art, Stelle und der Vorgangsnummer aus der Antwort darin. Die
  Meldungen von `pyspark` mit Abfrage und Werten sind abgeschaltet.
- **Läufe der Pipeline:** beim Start je Sammlung einer, dann nach jedem Abschluss und nach angenommenen Ereignissen.
  Ein Server startet nie zwei zugleich; wird während eines Laufs angestoßen, folgt genau ein weiterer. Gegen einen
  Lauf daneben (`sammlung-anlegen`, ein Lauf von vor dem Neustart) sichert sich die Pipeline selbst. Der Lauf bekommt
  `KOLOPHON_KATALOG` des Servers und eine eigene Prozessgruppe. Nach der Zeitgrenze und wenn der Server endet
  (SIGTERM, Strg+C), bekommt er Strg+C und nach `nachfrist_sekunden` SIGKILL, samt Unterprozessen; der Server
  wartet darauf.
- **Ohne Spark:** Ist sein Port zu, antwortet der Server binnen Sekunden mit 503; antwortet er nicht, nach
  `tabellen_zeitgrenze_sekunden` je Anfrage. Ein aufgegebenes Lesen läuft weiter; mehr als
  `tabellen_offen_hoechstens` sind nie offen, darüber kommt die 503 sofort. Aufnahmen und Bilder nimmt er weiter an.
- **Beenden:** Laufende Anfragen haben `beenden_sekunden`, dann werden sie abgebrochen.
- **Uploads:** Höchstens vier Bilder liegen zugleich im Speicher, weitere warten. Stockt ein Körper länger als
  `upload_stueck_sekunden` oder dauert er länger als `upload_sekunden`, antwortet der Server mit 503 und gibt den
  Platz frei. Wird der Platz unter der Wurzel
  knapp, antwortet der Server mit 503.
- **Regalplan:** `GET /v1/shelves` rechnet aus den eigenen angenommenen Ereignissen, ohne Pipeline und Spark. Er ist
  damit sofort und auch in einer leeren Sammlung da; die Regel steht in `core/` (`regalplan.py`).
- **Noch nicht verarbeitet:** Welche Bücher der Server bis zum nächsten Lauf aus Listen und Vorschlägen weglässt
  (offene Ereignisse und abgeschlossene Nachfotos), steht nur in `src/kolophon_server/verkauf/ausstehend.py`.
- **Parameter in Spark:** Der lokale Spark (4.1.0 mit Delta 4.3.0) bindet keine SQL-Parameter, weil der Parser von
  Delta sie fallen lässt. `tabellen/spark.py` gibt die Werte deshalb als Tabelle mit; im SQL-Text stehen sie nie.
- **Sicherung:** [`sicherung/`](../sicherung/README.md). Während sie läuft, wartet der Server mit dem Speichern; Geräteschlüssel
  sind nicht gesichert.
- **Noch offen:** `databricks-sql-connector` und die Anmeldung der Databricks App. Eine Begrenzung der Anfragen (429)
  gibt es in Phase 1 nicht.

## Tests

```sh
uv run --directory server pytest              # ohne Dienste
uv run --directory server pytest -m dienste   # mit PostgreSQL und Spark aus lokal/, einige Minuten
```

Die Dienste-Tests starten die Testumgebung bei Bedarf selbst, arbeiten in eigenen Schemas und entfernen sie
wieder. Zwei Läufe warten aufeinander; mit den Dienste-Tests von `lokal/` dürfen sie nicht gleichzeitig laufen.
