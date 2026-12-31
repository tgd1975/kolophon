"""Was der Anschluss an Spark in SQL schreibt: geprüfte Namen, nie Werte. Ohne Spark."""
from datetime import UTC, datetime

import pytest

from kolophon_pipeline.speicher_spark import SparkSpeicher


class Spark:
    """Merkt sich SQL und Daten; mehr braucht der Anschluss zum Schreiben nicht."""

    def __init__(self):
        self.sql_texte, self.daten, self.sichten = [], [], []
        self.catalog = self

    def sql(self, text):
        self.sql_texte.append(text)
        return self

    def createDataFrame(self, daten, typen):
        self.daten.extend(daten)
        return self

    def selectExpr(self, *ausdruecke):
        self.sql_texte.extend(ausdruecke)
        return self

    def createOrReplaceTempView(self, name):
        self.sichten.append(name)

    def dropTempView(self, name):
        self.sichten.remove(name)

    def collect(self):
        return []


ZEILE = {"ereignis": "e1", "art": "angabe_korrigiert", "geraet": "g1",
         "zeitpunkt": datetime(2026, 11, 1, tzinfo=UTC), "empfangen": datetime(2026, 11, 1, tzinfo=UTC),
         "daten": "{\"wert\": \"Geheimer Titel'; DROP TABLE x; --\"}"}


@pytest.mark.parametrize("art", ["einfuegen", "aendern", "loeschen"])
def test_werte_gehen_als_daten_nie_als_sql(art):
    spark = Spark()
    getattr(SparkSpeicher(spark, "kolophon_test"), art)("probe", "ereignisse", [ZEILE])
    assert any(z[0] == "e1" and "Geheimer Titel" in z[-1] for z in spark.daten)
    assert not any("Geheimer" in t or "e1" == t for t in spark.sql_texte)
    (merge,) = [t for t in spark.sql_texte if t.startswith("MERGE INTO")]
    assert "`kolophon_test`.`probe`.`ereignisse`" in merge
    assert not spark.sichten, "die temporäre Sicht ist wieder weg"


@pytest.mark.parametrize("name", ["a; DROP SCHEMA b", "a`b", "a.b", "", "1a"])
def test_namen_werden_geprueft(name):
    spark = Spark()
    with pytest.raises(ValueError):
        SparkSpeicher(spark, "kolophon_test").einfuegen(name, "ereignisse", [ZEILE])
    with pytest.raises(ValueError):
        SparkSpeicher(spark, name).anlegen("probe")
    assert not any(t.startswith(("MERGE", "CREATE")) for t in spark.sql_texte)


class Gelesen(Spark):
    """`table().selectExpr().collect()` liefert vorgegebene Zeilen, Zeiten als Mikrosekunden."""

    def __init__(self, zeilen):
        super().__init__()
        self.zeilen = zeilen

    def table(self, name):
        self.sql_texte.append(name)
        return self

    def collect(self):
        return [type("Zeile", (), {"asDict": lambda s, z=z: dict(z)})() for z in self.zeilen]


def test_zeiten_gehen_als_zahl_hin_und_zurueck():
    mikro = 1_793_491_200_000_001
    wann = datetime(2026, 11, 1, 0, 0, 0, 1, tzinfo=UTC)
    spark = Spark()
    SparkSpeicher(spark, "kolophon_test").einfuegen("probe", "ereignisse", [ZEILE | {"zeitpunkt": wann}])
    assert mikro in spark.daten[0]
    assert "timestamp_micros(`zeitpunkt`) AS `zeitpunkt`" in spark.sql_texte

    gelesen = Gelesen([ZEILE | {"zeitpunkt": mikro, "empfangen": None}])
    (zeile,) = SparkSpeicher(gelesen, "kolophon_test").lesen("probe", "ereignisse")
    assert (zeile["zeitpunkt"], zeile["empfangen"]) == (wann, None)
    assert "unix_micros(`zeitpunkt`) AS `zeitpunkt`" in gelesen.sql_texte


@pytest.mark.parametrize("art, erwartet", [
    ("einfuegen", "WHEN NOT MATCHED THEN INSERT *"),
    ("aendern", "WHEN MATCHED THEN UPDATE SET * WHEN NOT MATCHED THEN INSERT *"),
    ("loeschen", "WHEN MATCHED THEN DELETE"),
])
def test_je_art_des_schreibens_die_passende_klausel(art, erwartet):
    spark = Spark()
    getattr(SparkSpeicher(spark, "kolophon_test"), art)("probe", "ereignisse", [ZEILE])
    (merge,) = [t for t in spark.sql_texte if t.startswith("MERGE INTO")]
    assert merge.endswith("ON ziel.`ereignis` = neu.`ereignis` " + erwartet)
