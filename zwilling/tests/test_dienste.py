"""Gegen die lokale Testumgebung: Die Tabellen kommen aus Spark, das Ergebnis ist dasselbe."""
import json
import uuid

import pytest
from kolophon_lokal.pytest_fixtures import kolophon_umgebung, spark  # noqa: F401

from hilfen import Welt
from kolophon_pipeline.speicher_spark import SparkSpeicher
from kolophon_zwilling import cli

pytestmark = pytest.mark.dienste


@pytest.fixture
def spark_welt(kasten, tmp_path, spark, kolophon_umgebung):  # noqa: F811
    name = f"t-{uuid.uuid4().hex[:10]}"
    yield Welt(tmp_path / "bilder", kasten, speicher=SparkSpeicher(spark, kolophon_umgebung.katalog), sammlung=name)
    schema = f"{kolophon_umgebung.katalog}.{name.replace('-', '_')}"
    for zeile in spark.sql(f"SHOW TABLES IN {schema}").collect():
        if not zeile.isTemporary:
            spark.sql(f"DROP TABLE {schema}.{zeile.tableName}").collect()
    spark.sql(f"DROP SCHEMA {schema}").collect()


def test_ansehen_und_trainingsdaten_ueber_den_echten_zugang(spark_welt, tmp_path, monkeypatch):
    welt = spark_welt
    welt.lege_ab()
    welt.lauf()
    monkeypatch.setenv("KOLOPHON_BILDER", str(welt.ablage.wurzel))
    for befehl in ("ansehen", "trainingsdaten"):
        assert cli.main([befehl, "--sammlung", welt.sammlung]) == 0
    schema = welt.sammlung.replace("-", "_")
    buecher = list((tmp_path / "zwillinge" / schema).glob("*.json"))
    assert len(buecher) == len(welt.zeilen("exemplare")) > 0
    l = json.loads(buecher[0].read_text())
    assert {"gesehen", "gefragt", "fassung"} <= {e["art"] for e in l["eintraege"]}
    assert (tmp_path / "trainingsdaten" / schema / "ruecken_lesen.jsonl").read_text()
