"""Derselbe Weg gegen Spark Connect, Delta und Unity Catalog der lokalen Umgebung.

    uv run --directory pipeline pytest -m dienste

Jeder Test hat seine eigene Sammlung und räumt ihr Schema wieder weg.
"""
import json
import subprocess
import sys
import uuid

import pytest
from kolophon_lokal.pytest_fixtures import kolophon_umgebung, spark  # noqa: F401

import kolophon_contracts as vertrag
from hilfen import CONFIG, WURZEL, Welt
from kolophon_pipeline import cli, konfiguration
from kolophon_pipeline.kataloge import netz
from kolophon_pipeline.speicher_spark import SparkSpeicher

pytestmark = pytest.mark.dienste


@pytest.fixture
def sammlung(spark, kolophon_umgebung):  # noqa: F811
    name = f"t-{uuid.uuid4().hex[:10]}"
    yield name
    schema = f"{kolophon_umgebung.katalog}.{name.replace('-', '_')}"
    for zeile in spark.sql(f"SHOW TABLES IN {schema}").collect():
        if not zeile.isTemporary:
            spark.sql(f"DROP TABLE {schema}.{zeile.tableName}").collect()
    spark.sql(f"DROP SCHEMA {schema}").collect()


def _welt(tmp_path, kasten, sammlung, spark, umgebung) -> Welt:  # noqa: F811
    speicher = SparkSpeicher(spark, umgebung.katalog)
    return Welt(tmp_path / "ablage", kasten, speicher=speicher, sammlung=sammlung)


def _inhalt(welt) -> dict:
    schema = welt.sammlung.replace("-", "_")
    return {
        name: sorted(repr(z) for z in welt.speicher.lesen(schema, name))
        for name in vertrag.tabellen()
    }


def test_testkasten_laeuft_durch_und_ein_zweiter_lauf_aendert_nichts(
        tmp_path, kasten_vorlage, sammlung, spark, kolophon_umgebung, monkeypatch):  # noqa: F811
    welt = _welt(tmp_path, kasten_vorlage, sammlung, spark, kolophon_umgebung)
    # Mit den Schwellen aus config/, wie das Startprogramm weiter unten
    welt.konfig = konfiguration.laden(CONFIG, WURZEL / "prompts")
    welt.ereignis("vorgemerkt", {"bild": "00000000-0000-4000-8000-0000000000aa",
                                 "art_des_werts": "persoenlich", "grund": None})
    welt.lege_ab()
    welt.lauf()
    buch = min(z["exemplar"] for z in welt.zeilen("exemplare"))
    welt.ereignis("vorgemerkt", {"exemplar": buch, "art_des_werts": "persoenlich", "grund": None})
    welt.lauf()
    vorher, stand = _inhalt(welt), welt.stand()
    for name in ("ki_antworten", "buchruecken", "exemplare", "ausgaben", "standorte",
                 "vorschlaege", "rueckmeldungen", "aenderungen", "verkauf", "besondere",
                 "kennzahlen"):
        assert vorher[name], name
    assert len(welt.zeilen("fotos")) == len(kasten_vorlage)
    assert {z["stand"] for z in welt.zeilen("auftraege")} == {"verarbeitet"}

    aufrufe, abrufe = len(welt.modell.aufrufe), len(welt.kataloge.abrufe)
    welt.uhr.weiter(days=1)
    welt.lauf()
    assert _inhalt(welt) == vorher and welt.stand() == stand
    assert (len(welt.modell.aufrufe), len(welt.kataloge.abrufe)) == (aufrufe, abrufe)

    # Das Startprogramm findet alles vor: ohne Schlüssel und ohne Netz ändert es nichts
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)

    def kein_netz(kennung, zeitlimit):
        def abruf(url):
            raise AssertionError("Das Startprogramm sollte nichts abfragen")
        return abruf

    monkeypatch.setattr(netz, "abrufer", kein_netz)
    assert cli.main(["lauf", "--sammlung", sammlung, "--zweck", "aufloesen",
                     "--schema", sammlung.replace("-", "_"), "--wurzel", str(tmp_path / "ablage")]) == 0
    assert _inhalt(welt) == vorher and welt.stand() == stand


_SPARK_FEHLER = """
import sys
from pyspark.sql import SparkSession
from kolophon_pipeline.speicher_spark import SparkSpeicher

spark = SparkSession.builder.getOrCreate()
if sys.argv[1] == "still":
    SparkSpeicher(spark, "kolophon_test")
daten = spark.createDataFrame([("Geheimer Titel 9783000000010",)], "titel STRING")
try:
    daten.selectExpr("CAST(titel AS INT)").collect()
except Exception:
    pass
else:
    sys.exit("kein Fehler")
"""


def test_fehler_in_spark_schreibt_keine_werte_ins_protokoll(spark, kolophon_umgebung):  # noqa: F811
    def lauf(wie):
        ergebnis = subprocess.run([sys.executable, "-c", _SPARK_FEHLER, wie],
                                  capture_output=True, text=True, timeout=120, check=True)
        return ergebnis.stdout + ergebnis.stderr

    assert "Geheimer Titel" in lauf("laut"), "ohne Abschalten stünde der Wert im Protokoll"
    still = lauf("still")
    assert "Geheimer Titel" not in still and "9783000000010" not in still


def test_abbruch_und_neuer_lauf_in_delta(
        tmp_path, kleiner_kasten, sammlung, spark, kolophon_umgebung):  # noqa: F811
    welt = _welt(tmp_path, kleiner_kasten, sammlung, spark, kolophon_umgebung)
    welt.lege_ab()

    class Abbruch(Exception):
        pass

    def abbrechen(name):
        if name == "lesen":
            raise Abbruch

    with pytest.raises(Abbruch):
        welt.lauf(abbrechen)
    welt.lauf()
    ohne = Welt(tmp_path / "vergleich", kleiner_kasten, sammlung=sammlung)
    ohne.lege_ab()
    ohne.lauf()
    for name in ("buchruecken", "exemplare", "ausgaben", "standorte", "aenderungen"):
        assert sorted(map(repr, welt.zeilen(name))) == sorted(map(repr, ohne.zeilen(name))), name


def test_anpassen_ergaenzt_eine_alte_tabelle_und_der_lauf_geht_weiter(
        tmp_path, kleiner_kasten, sammlung, spark, kolophon_umgebung, caplog, monkeypatch):  # noqa: F811
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    welt = _welt(tmp_path, kleiner_kasten, sammlung, spark, kolophon_umgebung)
    schema = sammlung.replace("-", "_")
    ziel = f"{kolophon_umgebung.katalog}.{schema}"
    spark.sql(f"CREATE SCHEMA {ziel}").collect()
    # Wie von einer früheren Version: ohne eine freiwillige Spalte
    alt = [s for s in vertrag.tabelle("verkauf")["spalten"] if s["name"] != "gruppe"]
    spalten = ", ".join(f"`{s['name']}` {s['typ']}{' NOT NULL' if s['pflicht'] else ''}" for s in alt)
    spark.sql(f"CREATE TABLE {ziel}.verkauf ({spalten}) USING DELTA").collect()

    welt.lege_ab()
    aufruf = ["--sammlung", sammlung, "--zweck", "aufloesen", "--wurzel", str(tmp_path / "ablage")]
    assert cli.main(["lauf", *aufruf]) == 1
    assert "verkauf" in caplog.text and "gruppe" in caplog.text
    assert [z.tableName for z in spark.sql(f"SHOW TABLES IN {ziel}").collect()] == ["verkauf"]

    anpassen = ["anpassen", "--sammlung", sammlung, "--wurzel", str(tmp_path / "ablage")]
    assert cli.main(anpassen) == 0
    assert "gruppe" not in spark.table(f"{ziel}.verkauf").columns
    assert cli.main([*anpassen, "--ausfuehren"]) == 0
    assert "gruppe" in spark.table(f"{ziel}.verkauf").columns
    welt.lauf()
    assert welt.zeilen("verkauf")


def test_anpassen_nennt_unbekannte_spalten_und_kommt_ohne_schema_aus(
        tmp_path, sammlung, spark, kolophon_umgebung, capsys):  # noqa: F811
    schema = sammlung.replace("-", "_")
    ziel = f"{kolophon_umgebung.katalog}.{schema}"
    anpassen = ["anpassen", "--sammlung", sammlung, "--wurzel", str(tmp_path), "--json"]
    assert cli.main(anpassen) == 0
    assert json.loads(capsys.readouterr().out) == {"fehlt": {}, "unbekannt": {}}

    spark.sql(f"CREATE SCHEMA {ziel}").collect()
    spalten = ", ".join(f"`{s['name']}` {s['typ']}{' NOT NULL' if s['pflicht'] else ''}"
                        for s in vertrag.tabelle("verkauf")["spalten"])
    spark.sql(f"CREATE TABLE {ziel}.verkauf ({spalten}, spaeter STRING) USING DELTA").collect()
    assert cli.main(anpassen) == 0
    assert json.loads(capsys.readouterr().out) == {"fehlt": {}, "unbekannt": {"verkauf": ["spaeter"]}}
