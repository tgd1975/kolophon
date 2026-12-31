# Lokale Umgebung

Spark Connect, Unity Catalog und PostgreSQL am eigenen Rechner, so nah an Databricks wie möglich. Hintergrund:
[Architektur](../docs/architektur.md#lokale-umgebung).

## Voraussetzungen

Java 17 (`sudo apt install openjdk-17-jre-headless`), Docker 28 oder neuer, `uv`, die Schrift DejaVu
(`fonts-dejavu-core`), rund 2 GB freier Arbeitsspeicher und 2 GB Platz. Der erste Start lädt Pakete und Images.

## Bedienung

Vom Repository aus:

```sh
uv run --project lokal kolophon-lokal start    # wartet, bis alles antwortet; ein zweiter Aufruf ändert nichts
uv run --project lokal kolophon-lokal status
uv run --project lokal kolophon-lokal stop     # beendet nur selbst Gestartetes, die Daten bleiben
```

| Option | Bedeutung |
| --- | --- |
| `--umgebung test` (Vorgabe) oder `echt` | getrennte Ordner, Kataloge und Ports |
| `--wurzel <Ordner>` oder `KOLOPHON_DATA` | Datenordner; Vorgabe `data/` im Haupt-Ordner, auch aus einem Worktree |

**Vor einem Wechsel der Version oder der Ports:** `stop`, dann `start`. Ein laufender Spark-Server behält seine
alten Einstellungen.

Daten- und Konfigurationsordner dürfen in einem Git-Verzeichnis nur liegen, wenn `.gitignore` sie ausschließt;
sonst startet nichts. Pfade mit Leerraum, Doppelpunkt, Beistrich oder Anführungszeichen werden abgelehnt.

| Umgebung | Spark Connect | Unity Catalog | PostgreSQL | Katalog und Datenbank |
| --- | --- | --- | --- | --- |
| `test` | 15102 | 18180 | 15532 | `kolophon_test` |
| `echt` | 15002 | 18080 | 15432 | `kolophon` |

Ports ändern: `KOLOPHON_TEST_SPARK_PORT`, `KOLOPHON_TEST_UC_PORT`, `KOLOPHON_TEST_PG_PORT`, für `echt` entsprechend.

Wo was liegt:

- `data/<umgebung>/`: Bilder (entspricht dem Volume), Tabellen, Unity Catalog, PostgreSQL (nur für dich lesbar)
- `~/.config/kolophon/`: Passwort von PostgreSQL und Token von Spark (nur für dich lesbar). Wer `data/` als Ganzes
  kopiert, braucht sie dazu. Zum Sichern dient [`sicherung/`](../sicherung/README.md), das beide nicht braucht.
- `~/.cache/kolophon/`: Java-Pakete, Zwischendateien, Protokoll von Spark (`logs/<umgebung>/spark.log`)

Unity Catalog merkt sich die Tabellen mit vollem Pfad: Der Datenordner lässt sich nicht einfach verschieben, und eine
von Hand kopierte Fassung gehört an denselben Pfad zurück. Für eine Datei von [`sicherung/`](../sicherung/README.md)
gilt das nicht: Sie lässt sich in jede leere Umgebung einspielen.

Die Protokolle der Container zeigt `docker logs kolophon-<umgebung>-unitycatalog` (bzw. `-postgres`).

## Zugang

| Dienst | Schutz |
| --- | --- |
| Spark Connect | nur `127.0.0.1`, dazu ein Token, beim ersten Start zufällig erzeugt |
| PostgreSQL | nur `127.0.0.1`, Passwort |
| Unity Catalog | nur `127.0.0.1` und eigenes Docker-Netz, **ohne Anmeldung**: Jedes Programm am Rechner kann den Katalog lesen und ändern |

Das Token geht nur über die Variable `SPARK_CONNECT_AUTHENTICATE_TOKEN` an Server und Client, nie in eine
Befehlszeile oder ein Protokoll. Wer das Token hat, kann über Spark beliebigen Code als dein Benutzer ausführen.
Die Adresse lautet deshalb `sc://localhost:…`: Mit `127.0.0.1` würde der Client TLS versuchen.

Restrisiko: Setzt sich ein Programm eines anderen Kontos nach dem Start auf denselben Port unter `[::1]`, könnte ein
Client ihm das Token schicken. `start` prüft das nur beim Aufruf. Ein neues Token entsteht, wenn du nach `stop` die
Datei `~/.config/kolophon/spark-<umgebung>.token` löschst.

## Pipeline und Server anschließen

`start` schreibt `data/<umgebung>/laufzeit/verbindung.env`; `status --env` gibt dasselbe aus. Beides enthält
keine Geheimnisse, sondern verweist auf die Dateien:

```sh
eval "$(uv run --project lokal kolophon-lokal status --env)"
```

| Variable | Inhalt |
| --- | --- |
| `SPARK_REMOTE`, `SPARK_CONNECT_AUTHENTICATE_TOKEN` | `SparkSession.builder.getOrCreate()` verbindet sich damit von selbst; der Code bleibt wie in Databricks |
| `KOLOPHON_KATALOG` | Katalog für die dreiteiligen Tabellennamen |
| `KOLOPHON_BILDER` | Wurzel der Bilder |
| `KOLOPHON_UC_URL` | Unity Catalog |
| `KOLOPHON_BESONDERE` | eigene Listen für besondere Bücher: `besondere.toml` im Datenordner, falls vorhanden, sonst nicht gesetzt. Wer die Datei neu anlegt, holt die Zeilen mit `status --env` noch einmal. Selbst gesetzt geht vor |
| `PGHOST`, `PGPORT`, `PGUSER`, `PGDATABASE`, `PGPASSFILE` | PostgreSQL; `psycopg` und `psql` lesen sie ohne weitere Angaben |

Pipeline und Server verwenden als Client `pyspark-client`, nicht `pyspark` (beide liefern dasselbe Modul).

Der lokale Spark (4.1.0 mit Delta 4.3.0) bindet keine SQL-Parameter (`args`), Werte gehen deshalb als Tabelle mit
(`spark.sql(text, werte=df)`) und nie in den SQL-Text.

Ein Programm kommt mit einer Sitzung aus (`getOrCreate()`). Wer viele Sitzungen anlegt und wegwirft, kann sich in
`pyspark` 4.1.0 verklemmen: Beim Aufräumen einer alten Sitzung schließt es den gemeinsamen Threadpool.

In Python-Tests (`kolophon-lokal` als editierbare Entwicklungs-Abhängigkeit, dazu `pytest`):

```python
# conftest.py
pytest_plugins = ["kolophon_lokal.pytest_fixtures"]

def test_beispiel(spark, testschema):
    spark.createDataFrame([(1,)], "n int").write.saveAsTable(f"{testschema}.t")
```

`kolophon_umgebung`, `spark` und `testschema` arbeiten immer in `test`. Läuft die Umgebung nicht, startet die
Fixture sie und stoppt sie am Ende wieder. Solange die Fixtures gelten, stehen alle Variablen oben samt Token in
`os.environ`; der getestete Code braucht nichts Eigenes für die lokale Umgebung.

## Tabellen wie in Databricks

Tabellen ohne Angabe sind Delta, verwaltete Tabellen bekommen `catalogManaged` von selbst: `saveAsTable` und
`MERGE` funktionieren ohne Zusatz. Zwei Grenzen:

- In SQL und bei `writeTo` muss das Format dastehen (`CREATE TABLE … USING DELTA`, `.using("delta")`). Sonst
  lehnt Unity Catalog lokal ab. Die Angabe gilt auch in Databricks.
- Delta gibt es lokal nur als Tabelle. Unter einem Pfad wird es zwar geschrieben (`write.save(ordner)`), lässt
  sich aber nicht wieder lesen. Parquet, JSON und CSV unter einem Pfad gehen.

## Künstliche Regalbilder

```sh
uv run --project lokal python -m kolophon_lokal.regalbilder <Zielordner> --startwert 1
```

`erzeuge_kasten(startwert)` liefert Bilder samt Wahrheit (Rahmen, Titel, Autor, Sprache). Anschnitte unter 20 Pixeln
stehen als `rest` darin; eine Auswertung zählt sie weder als gefunden noch als übersehen. Ein Kasten hat zwei
Böden mit je drei überlappenden Bildern, zwei gleiche Bücher nebeneinander und einen unlesbaren Rücken. Titel
und Autoren sind erfunden. Gleicher Startwert ergibt auf demselben Rechner gleiche Bilder.

## Serverless-Prüfung

```sh
uv run --project lokal python -m kolophon_lokal.serverless pipeline/
```

Meldet RDDs, `sparkContext`, `checkpoint`, `cache`/`persist`, globale temporäre Views, `CACHE TABLE`, unzulässige
Spark-Einstellungen und Stream-Auslöser, auch in `.sql`-Dateien. Begründete Ausnahme: `# serverless-ok: Grund` in
der Zeile (in SQL `-- serverless-ok: Grund`).

Die Prüfung liest nur den Text. Sie folgt Variablen innerhalb einer Datei, ohne Geltungsbereiche zu unterscheiden.
**Nicht erkannt** werden:

- SQL oder Schlüssel, die aus Funktionen, Parametern, Schleifen, `join` oder einer anderen Datei kommen, auch mit `+=` zusammengesetztes
- Einstellungen in Backticks (``SET `spark.…` ``)
- SQL aus anderen Dateien als `.py` und `.sql`, etwa YAML, und Notebooks
- Aufrufe über `getattr` oder umbenannte Methoden (`f = df.cache; f()`)
- kleingeschriebenes SQL in Variablen, die nie sichtbar an `sql()` gehen

Verlässlich ist deshalb erst der Testkasten in Databricks.

## Tests

```sh
uv run --directory lokal pytest              # ohne Dienste, wenige Sekunden
uv run --directory lokal pytest -m dienste   # startet und stoppt die Testumgebung selbst, einige Minuten
```

Die Dienste-Tests brauchen eine gestoppte Testumgebung, sonst scheitern sie, und legen ihre Daten unter
`~/.cache/kolophon/dienste-tests/` ab.

## Funktionstest

```sh
uv run --project server --frozen python -m kolophon_lokal.funktionstest   # Testumgebung muss gestoppt sein
```

Der Gesamtlauf für Phase 1: künstlicher Kasten, echter Server, echtes Spark, Unity Catalog und PostgreSQL in der
Testumgebung, Modell und Kataloge nachgestellt. Er läuft in der Umgebung des Servers, weil er dessen Pakete braucht.
Die Nachstellung hängt nur er an (`funktionstest/haken/`), und sie greift nur im Testkatalog und auf den
Vorgabe-Ports der Testumgebung; eigene Ports gelten für ihn nicht. Anleitung samt Test mit
Handy und Regal: [docs/funktionstest.md](../docs/funktionstest.md).

## Versionen ändern

Versionen stehen in `src/kolophon_lokal/versionen.py` (dazu `pyspark` in `pyproject.toml`), Images mit dem Digest
ihrer Manifestliste (`docker buildx imagetools inspect <name>:<tag>`), die Java-Pakete mit
Prüfsumme in `src/kolophon_lokal/jars.lock`: je Zeile Gruppe (`uc` oder `spark`), SHA-256 und Pfad auf Maven
Central. Die Liste entstand aus der Auflösung der Abhängigkeiten von `unitycatalog-server`, `delta-spark_4.1_2.13`
und `unitycatalog-spark_4.1_2.13` mit Ivy (liegt `pyspark` bei); für `spark` ohne das, was `pyspark` schon enthält.
