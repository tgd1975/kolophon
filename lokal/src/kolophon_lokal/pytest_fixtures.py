"""Fixtures für Tests gegen die lokale Umgebung. In conftest.py:

    pytest_plugins = ["kolophon_lokal.pytest_fixtures"]

Immer die Umgebung test, nie echt. Läuft sie nicht, wird sie gestartet und am Ende wieder gestoppt.
Solange die Fixtures gelten, stehen SPARK_REMOTE, das Token, PG* und KOLOPHON_* in os.environ: Der getestete
Code verbindet sich damit ohne eigene Angaben, so wie in Databricks.
"""
import contextlib
import os
import shutil
import subprocess
import uuid
from pathlib import Path

import pytest

from . import docker, einstellungen, prozess

PROJEKT = Path(__file__).resolve().parents[2]  # lokal/, das Paket wird als editierbarer Pfad eingebunden


def _befehl(e, was):
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    uv = shutil.which("uv") or "uv"
    subprocess.run(
        [uv, "run", "--project", str(PROJEKT), "kolophon-lokal", was, "--umgebung", "test", "--wurzel", str(e.wurzel)],
        check=was == "start", env=env,
    )


@contextlib.contextmanager
def umgebung_fuer_tests(e):
    lief_schon = prozess.laufend(e.spark_pidfile) is not None or any(
        docker.laeuft(e.container(name)) for name in ("unitycatalog", "postgres")
    )
    try:
        _befehl(e, "start")  # ergänzt nur, was fehlt
        with pytest.MonkeyPatch.context() as mp:
            for name, wert in e.umgebungsvariablen().items():
                mp.setenv(name, wert)
            yield e
    finally:
        if not lief_schon:
            _befehl(e, "stop")


@pytest.fixture(scope="session")
def kolophon_umgebung():
    with umgebung_fuer_tests(einstellungen.lade("test")) as e:
        yield e


@pytest.fixture(scope="session")
def spark(kolophon_umgebung):
    from pyspark.sql import SparkSession

    sitzung = SparkSession.builder.remote(kolophon_umgebung.spark_remote).create()
    yield sitzung
    sitzung.stop()


@pytest.fixture
def testschema(spark, kolophon_umgebung):
    """Ein leeres Schema im Testkatalog, nach dem Test samt Tabellen entfernt."""
    name = f"{kolophon_umgebung.katalog}.t_{uuid.uuid4().hex[:10]}"
    spark.sql(f"CREATE SCHEMA {name}").collect()
    yield name
    for zeile in spark.sql(f"SHOW TABLES IN {name}").collect():
        if not zeile.isTemporary:
            spark.sql(f"DROP TABLE {name}.{zeile.tableName}").collect()
    spark.sql(f"DROP SCHEMA {name}").collect()
