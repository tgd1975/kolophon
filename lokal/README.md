# Lokale Umgebung

Spark Connect, Unity Catalog und PostgreSQL am eigenen Rechner, so nah an Databricks wie möglich. Hintergrund:
[Architektur](../docs/architektur.md#lokale-umgebung).

## Voraussetzungen

Java 17 (`sudo apt install openjdk-17-jre-headless`), Docker, `uv`, die Schrift DejaVu (`fonts-dejavu-core`),
rund 2 GB freier Arbeitsspeicher und 2 GB Platz. Der erste Start lädt Pakete und Images.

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

| Umgebung | Spark Connect | Unity Catalog | PostgreSQL | Katalog und Datenbank |
| --- | --- | --- | --- | --- |
| `test` | 15102 | 18180 | 15532 | `kolophon_test` |
| `echt` | 15002 | 18080 | 15432 | `kolophon` |

Ports ändern: `KOLOPHON_TEST_SPARK_PORT`, `KOLOPHON_TEST_UC_PORT`, `KOLOPHON_TEST_PG_PORT`, für `echt` entsprechend.

Wo was liegt:

- `data/<umgebung>/`: Bilder (entspricht dem Volume), Tabellen, Unity Catalog, PostgreSQL
- `~/.config/kolophon/`: Passwort von PostgreSQL (nur für dich lesbar). Gehört mit in die Sicherung.
- `~/.cache/kolophon/`: Java-Pakete, Zwischendateien, Protokoll von Spark (`logs/<umgebung>/spark.log`)

Unity Catalog merkt sich die Tabellen mit vollem Pfad: Der Datenordner lässt sich nicht einfach verschieben, und eine
Sicherung gehört an denselben Pfad zurück.

Die Protokolle der Container zeigt `docker logs kolophon-<umgebung>-unitycatalog` (bzw. `-postgres`).

## Pipeline und Server anschließen

`start` schreibt `data/<umgebung>/laufzeit/verbindung.env`; `status --env` gibt dasselbe aus:

```sh
eval "$(uv run --project lokal kolophon-lokal status --env)"
```

| Variable | Inhalt |
| --- | --- |
| `SPARK_REMOTE` | `SparkSession.builder.getOrCreate()` verbindet sich damit von selbst; der Code bleibt wie in Databricks |
| `KOLOPHON_KATALOG` | Katalog für die dreiteiligen Tabellennamen |
| `KOLOPHON_BILDER` | Wurzel der Bilder |
| `KOLOPHON_UC_URL` | Unity Catalog |
| `PGHOST`, `PGPORT`, `PGUSER`, `PGDATABASE`, `PGPASSFILE` | PostgreSQL; `psycopg` und `psql` lesen sie ohne weitere Angaben |

Pipeline und Server verwenden als Client `pyspark-client`, nicht `pyspark` (beide liefern dasselbe Modul).

In Python-Tests (`kolophon-lokal` als editierbare Entwicklungs-Abhängigkeit, dazu `pytest`):

```python
# conftest.py
pytest_plugins = ["kolophon_lokal.pytest_fixtures"]

def test_beispiel(spark, testschema):
    spark.sql(f"CREATE TABLE {testschema}.t (n INT) USING DELTA "
              "TBLPROPERTIES ('delta.feature.catalogManaged'='supported')")
```

`kolophon_umgebung`, `spark` und `testschema` arbeiten immer in `test`. Läuft die Umgebung nicht, startet die
Fixture sie und stoppt sie am Ende wieder.

## Künstliche Regalbilder

```sh
uv run --project lokal python -m kolophon_lokal.regalbilder <Zielordner> --startwert 1
```

`erzeuge_kasten(startwert)` liefert Bilder samt Wahrheit (Rahmen, Titel, Autor, Sprache). Ein Kasten hat zwei
Böden mit je drei überlappenden Bildern, zwei gleiche Bücher nebeneinander und einen unlesbaren Rücken. Titel
und Autoren sind erfunden. Gleicher Startwert ergibt auf demselben Rechner gleiche Bilder.

## Serverless-Prüfung

```sh
uv run --project lokal python -m kolophon_lokal.serverless pipeline/
```

Meldet RDDs, `sparkContext`, `checkpoint`, `cache`/`persist`, globale temporäre Views, `CACHE TABLE`, unzulässige
Spark-Einstellungen und Stream-Auslöser. Begründete Ausnahme: `# serverless-ok: Grund` in der Zeile. Die Prüfung
liest nur den Text; was erst zur Laufzeit zusammengesetzt wird, sieht sie nicht.

## Tests

```sh
uv run --directory lokal pytest              # ohne Dienste, wenige Sekunden
uv run --directory lokal pytest -m dienste   # startet und stoppt die Testumgebung selbst, rund 2 Minuten
```

Die Dienste-Tests brauchen eine gestoppte Testumgebung und legen ihre Daten unter `~/.cache/kolophon/dienste-tests/`
ab.

## Versionen ändern

Versionen stehen in `src/kolophon_lokal/versionen.py` (dazu `pyspark` in `pyproject.toml`), die Java-Pakete mit
Prüfsumme in `src/kolophon_lokal/jars.lock`: je Zeile Gruppe (`uc` oder `spark`), SHA-256 und Pfad auf Maven
Central. Die Liste entstand aus der Auflösung der Abhängigkeiten von `unitycatalog-server`, `delta-spark_4.1_2.13`
und `unitycatalog-spark_4.1_2.13` mit Ivy (liegt `pyspark` bei); für `spark` ohne das, was `pyspark` schon enthält.
