"""Startet die ganze Testumgebung mit eigenen Ordnern und prüft sie. Lauf: pytest -m dienste."""
import contextlib
import os
import subprocess
import uuid
from dataclasses import replace
from pathlib import Path

import pytest

from kolophon_lokal import dienste, docker, einstellungen, lauschen, prozess, versionen

pytestmark = pytest.mark.dienste


@pytest.fixture(scope="module")
def e():
    basis = einstellungen.lade("test").cache / "dienste-tests"
    env = dict(os.environ, KOLOPHON_DATA=str(basis / "daten"), KOLOPHON_CONFIG=str(basis / "konfig"))
    env.pop("KOLOPHON_CACHE", None)
    return einstellungen.lade("test", env)


@pytest.fixture(scope="module")
def laufend(e):
    if any(z.laeuft for z in dienste.status(e)) or docker.vorhanden(e.container("postgres")):
        pytest.fail("Die Testumgebung läuft schon; erst 'kolophon-lokal stop', der Test stoppt sie selbst")
    try:
        dienste.start(e)
        with pytest.MonkeyPatch.context() as mp:
            mp.setenv("SPARK_CONNECT_AUTHENTICATE_TOKEN", e.spark_tokendatei.read_text())
            yield e
    finally:
        dienste.stop(e)


# Sitzungen bleiben bis zum Ende referenziert: Räumt Python eine weg, schließt pyspark in ihrem __del__ den
# gemeinsamen Threadpool, auch mitten in einem submit desselben Threads, und der Lauf verklemmt sich.
_ALLE_SITZUNGEN = []


@pytest.fixture
def sitzung(laufend):
    """Öffnet Spark-Sitzungen und schließt sie: Eine offene Sitzung sucht sonst beim Beenden den Server."""
    from pyspark.sql import SparkSession

    offen = []

    def neu():
        offen.append(SparkSession.builder.remote(laufend.spark_remote).create())
        _ALLE_SITZUNGEN.append(offen[-1])
        return offen[-1]

    yield neu
    for s in offen:
        s.stop()


def test_alles_antwortet(laufend):
    assert [(z.name, z.laeuft) for z in dienste.status(laufend)] == [
        ("unitycatalog", True), ("postgres", True), ("spark", True),
    ]
    assert (laufend.laufzeit / "verbindung.env").exists()


def test_zweiter_start_aendert_nichts(laufend):
    pid = prozess.laufend(laufend.spark_pidfile)
    ids = [docker.kennung(laufend.container(n)) for n in ("unitycatalog", "postgres")]
    passwort = laufend.pg_passwortdatei.read_text()
    dienste.start(laufend)
    assert prozess.laufend(laufend.spark_pidfile) == pid
    assert [docker.kennung(laufend.container(n)) for n in ("unitycatalog", "postgres")] == ids
    assert laufend.pg_passwortdatei.read_text() == passwort


def test_nur_an_127_0_0_1(laufend):
    vom_spark = lauschen.lauschende_von(prozess.laufend(laufend.spark_pidfile))
    assert laufend.spark_port in {s.port for s in vom_spark}
    assert all(s.nur_lokal for s in vom_spark), vom_spark
    for port in (laufend.spark_port, laufend.uc_port, laufend.pg_port):
        sockets = [s for s in lauschen.lauschende() if s.port == port]
        assert sockets and all(s.nur_lokal for s in sockets), (port, sockets)
    for name in ("unitycatalog", "postgres"):
        bindungen = docker.untersuche(laufend.container(name))["HostConfig"]["PortBindings"]
        assert [b["HostIp"] for liste in bindungen.values() for b in liste] == ["127.0.0.1"]


def test_merge_zweimal_ohne_dubletten_in_verwalteter_tabelle(laufend, sitzung):
    spark = sitzung()
    assert spark.version == versionen.SPARK
    schema = f"{laufend.katalog}.probe_{uuid.uuid4().hex[:8]}"
    tabelle = f"{schema}.buecher"
    spark.sql(f"CREATE SCHEMA {schema}").collect()
    try:
        spark.sql(
            f"CREATE TABLE {tabelle} (id STRING NOT NULL, titel STRING) USING DELTA "
            "TBLPROPERTIES ('delta.feature.catalogManaged'='supported')"
        ).collect()
        spark.createDataFrame([("a", "Тихая река"), ("b", "Müller")], "id string, titel string") \
            .createOrReplaceTempView("neu")
        for _ in range(2):
            spark.sql(
                f"MERGE INTO {tabelle} z USING neu q ON z.id = q.id "
                "WHEN MATCHED AND NOT (z.titel <=> q.titel) THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *"
            ).collect()
        assert [tuple(r) for r in spark.table(tabelle).orderBy("id").collect()] == [("a", "Тихая река"), ("b", "Müller")]
        ort = spark.sql(f"DESCRIBE TABLE EXTENDED {tabelle}").where("col_name = 'Location'").collect()[0]["data_type"]
        assert str(laufend.tabellen) in ort
    finally:
        spark.sql(f"DROP TABLE IF EXISTS {tabelle}").collect()
        spark.sql(f"DROP SCHEMA IF EXISTS {schema}").collect()


def test_strenges_sql_utc_und_keine_rdds(laufend, sitzung):
    spark = sitzung()
    assert spark.conf.get("spark.sql.session.timeZone") == "UTC"
    with pytest.raises(Exception, match="CAST_INVALID_INPUT"):
        spark.sql("SELECT CAST('x' AS INT)").collect()
    with pytest.raises(Exception, match="(?i)sparkContext"):
        spark.sparkContext


def test_python_funktionen_laufen_auf_dem_server(laufend, sitzung):
    spark = sitzung()

    def doppelt(stapel):
        for tabelle in stapel:
            yield tabelle.assign(n=tabelle.n * 2)

    ergebnis = spark.createDataFrame([(1,), (2,)], "n long").mapInPandas(doppelt, "n long").collect()
    assert sorted(r.n for r in ergebnis) == [2, 4]


def _psql(e, pgpass):
    return subprocess.run(
        ["docker", "run", "--rm", "--network", "host", "--pull", "never", "--user", f"{os.getuid()}:{os.getgid()}",
         "-v", "/etc/passwd:/etc/passwd:ro", "-v", f"{pgpass}:/pgpass:ro", "-e", "PGPASSFILE=/pgpass",
         versionen.POSTGRES_IMAGE, "psql", "-w", "-h", "127.0.0.1", "-p", str(e.pg_port), "-U", e.pg_benutzer,
         "-d", e.pg_datenbank, "-tAc", "select current_setting('timezone')"],
        capture_output=True, text=True, timeout=60,
    )


def test_postgres_vom_rechner_aus_nur_mit_passwort(laufend, tmp_path):
    richtig = _psql(laufend, laufend.pgpassdatei)
    assert richtig.stdout.strip() == "UTC", richtig.stderr
    falsch = tmp_path / "pgpass"
    falsch.write_text(f"127.0.0.1:{laufend.pg_port}:*:*:falsch\n")
    falsch.chmod(0o600)
    abgelehnt = _psql(laufend, falsch)
    assert abgelehnt.returncode != 0 and "password authentication failed" in abgelehnt.stderr, abgelehnt.stderr


def test_anderer_datenordner_wird_nicht_angefasst(laufend, tmp_path):
    anderer = replace(laufend, wurzel=tmp_path / "anderer")
    with pytest.raises(dienste.StartFehler, match=str(laufend.wurzel)):
        dienste.start(anderer)
    dienste.stop(anderer)
    assert all(z.laeuft for z in dienste.status(laufend))


def test_neustart_behaelt_die_daten(laufend, sitzung):
    spark = sitzung()
    schema = f"{laufend.katalog}.bleibt_{uuid.uuid4().hex[:8]}"
    spark.sql(f"CREATE SCHEMA {schema}").collect()
    spark.sql(f"CREATE TABLE {schema}.t (n INT) USING DELTA").collect()
    spark.sql(f"INSERT INTO {schema}.t VALUES (1)").collect()
    spark.stop()
    dienste.stop(laufend)
    assert not any(z.laeuft for z in dienste.status(laufend))
    for port in (laufend.spark_port, laufend.uc_port, laufend.pg_port):
        assert not [s for s in lauschen.lauschende() if s.port == port]
    assert not docker.vorhanden(laufend.container("postgres"))
    dienste.start(laufend)
    spark = sitzung()
    assert [r.n for r in spark.table(f"{schema}.t").collect()] == [1]
    spark.sql(f"DROP TABLE {schema}.t").collect()
    spark.sql(f"DROP SCHEMA {schema}").collect()


def test_befehlszeile_status(laufend):
    env = dict(os.environ, KOLOPHON_DATA=str(laufend.wurzel), KOLOPHON_CONFIG=str(laufend.konfig))
    lauf = subprocess.run(["kolophon-lokal", "status"], capture_output=True, text=True, env=env)
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    for name in ("unitycatalog", "postgres", "spark"):
        assert name in lauf.stdout
    als_env = subprocess.run(["kolophon-lokal", "status", "--env"], capture_output=True, text=True, env=env)
    assert f"export SPARK_REMOTE={laufend.spark_remote}" in als_env.stdout
    assert laufend.spark_tokendatei.read_text() not in als_env.stdout + lauf.stdout


def test_fixtures_nutzen_die_laufende_umgebung(laufend):
    """So binden Pipeline und Server die Umgebung ein (kolophon_lokal.pytest_fixtures)."""
    env = dict(os.environ, KOLOPHON_DATA=str(laufend.wurzel), KOLOPHON_CONFIG=str(laufend.konfig))
    env.pop("SPARK_CONNECT_AUTHENTICATE_TOKEN")  # Adresse und Token müssen allein aus den Fixtures kommen
    beispiel = Path(__file__).parent / "beispiel_fixture.py"
    lauf = subprocess.run(
        ["python", "-m", "pytest", "-q", "-o", "addopts=", "-p", "no:cacheprovider", str(beispiel)],
        capture_output=True, text=True, env=env, timeout=300,
    )
    assert lauf.returncode == 0, lauf.stdout + lauf.stderr
    assert all(z.laeuft for z in dienste.status(laufend)), "die Fixture stoppt nur, was sie selbst gestartet hat"


@pytest.mark.parametrize("adresse", ["sc://localhost:{port}", "sc://127.0.0.1:{port}",
                                     "sc://localhost:{port}/;token=falsch"])
def test_ohne_das_token_wird_abgelehnt(laufend, adresse, monkeypatch):
    from pyspark.sql import SparkSession

    monkeypatch.delenv("SPARK_CONNECT_AUTHENTICATE_TOKEN")
    fremd = SparkSession.builder.remote(adresse.format(port=laufend.spark_port)).create()
    _ALLE_SITZUNGEN.append(fremd)
    try:
        with pytest.raises(Exception, match="UNAUTHENTICATED"):
            fremd.sql("SELECT 1").collect()
    finally:
        with contextlib.suppress(Exception):
            fremd.stop()


def test_token_steht_in_keinem_protokoll(laufend):
    token = laufend.spark_tokendatei.read_text()
    assert token not in (laufend.logs / "spark.log").read_text(errors="replace")
    pid = prozess.laufend(laufend.spark_pidfile)
    assert token.encode() not in Path(f"/proc/{pid}/cmdline").read_bytes()


def test_tabellen_ohne_zusatz_sind_verwaltete_delta_tabellen(laufend, sitzung):
    """Der Pipeline-Code braucht nichts, was es nur lokal gibt."""
    spark = sitzung()
    schema = f"{laufend.katalog}.nackt_{uuid.uuid4().hex[:8]}"
    spark.sql(f"CREATE SCHEMA {schema}").collect()
    try:
        df = spark.createDataFrame([(1,)], "n int")
        df.write.saveAsTable(f"{schema}.a")
        df.write.mode("append").saveAsTable(f"{schema}.a")
        df.writeTo(f"{schema}.b").using("delta").createOrReplace()
        spark.sql(f"CREATE TABLE {schema}.c (n INT) USING DELTA").collect()
        for name in ("a", "b", "c"):
            detail = spark.sql(f"DESCRIBE DETAIL {schema}.{name}").collect()[0]
            assert detail["format"] == "delta" and "catalogManaged" in detail["tableFeatures"], name
        assert spark.table(f"{schema}.a").count() == 2
    finally:
        for name in ("a", "b", "c"):
            spark.sql(f"DROP TABLE IF EXISTS {schema}.{name}").collect()
        spark.sql(f"DROP SCHEMA {schema}").collect()


def test_delta_unter_einem_pfad_laesst_sich_lokal_nicht_lesen(laufend, sitzung, tmp_path):
    """Bekannter Unterschied zu Databricks, steht in der Architektur: Die Vorgabe catalogManaged gilt für jede
    neue Delta-Tabelle. Unter einem Pfad wird sie geschrieben, gelesen werden darf sie nur über einen Namen."""
    spark = sitzung()
    df = spark.createDataFrame([(1,)], "n int")
    df.write.save(str(tmp_path / "delta"))
    with pytest.raises(Exception, match="DELTA_PATH_BASED_ACCESS_TO_CATALOG_MANAGED_TABLE_BLOCKED"):
        spark.read.load(str(tmp_path / "delta")).count()
    df.write.parquet(str(tmp_path / "parquet"))
    assert spark.read.parquet(str(tmp_path / "parquet")).count() == 1
