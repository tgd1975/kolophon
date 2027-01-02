"""Was der Anschluss an Spark in SQL schreibt: geprüfte Namen, nie Werte. Ohne Spark."""
from datetime import UTC, datetime
from types import SimpleNamespace

import kolophon_contracts as vertrag
import pytest

from kolophon_pipeline.speicher_spark import SchemaVeraltet, SparkSpeicher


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


class MitTabellen(Spark):
    """Die vorhandenen Tabellen mit ihren Spalten; `SHOW TABLES` und `table().columns`."""

    def __init__(self, tabellen: dict[str, list[str]], schema_da: bool = True):
        super().__init__()
        self.tabellen, self._ergebnis = tabellen, []
        self.catalog = SimpleNamespace(databaseExists=lambda name: schema_da)

    def sql(self, text):
        self.sql_texte.append(text)
        self._ergebnis = [SimpleNamespace(tableName=n) for n in self.tabellen] \
            if text.startswith("SHOW TABLES") else []
        return self

    def table(self, name):
        return SimpleNamespace(columns=self.tabellen[name.rsplit(".", 1)[1].strip("`")])

    def collect(self):
        return self._ergebnis

    def aenderungen(self) -> list[str]:
        return [t for t in self.sql_texte if t.startswith(("CREATE TABLE", "ALTER"))]


def _spalten(tabelle, *ohne) -> list[str]:
    return [s["name"] for s in vertrag.tabelle(tabelle)["spalten"] if s["name"] not in ohne]


def test_fehlt_eine_spalte_bricht_der_lauf_vor_dem_ersten_schreiben_ab():
    # `aufnahmen` steht im Vertrag vorn und fehlt ganz: Auch sie wird dann nicht angelegt
    spark = MitTabellen({"verkauf": _spalten("verkauf", "gruppe", "angenommen")})
    with pytest.raises(SchemaVeraltet) as fehler:
        SparkSpeicher(spark, "kolophon_test").anlegen("probe")
    assert not spark.aenderungen()
    meldung = str(fehler.value)
    assert all(w in meldung for w in ("verkauf", "gruppe", "angenommen", "anpassen"))


def test_vollstaendige_und_zusaetzliche_spalten_stoeren_nicht():
    spark = MitTabellen({"verkauf": [*_spalten("verkauf"), "eigene"]})
    SparkSpeicher(spark, "kolophon_test").anlegen("probe")
    angelegt = [t for t in spark.sql_texte if t.startswith("CREATE TABLE")]
    assert len(angelegt) == len(vertrag.tabellen()) - 1
    assert not any(t.startswith("ALTER") for t in spark.sql_texte)


def test_anpassen_nennt_ohne_schalter_nur_was_fehlt():
    """S3: Eine Migration geschieht nie nebenbei."""
    spark = MitTabellen({"verkauf": _spalten("verkauf", "gruppe")})
    assert SparkSpeicher(spark, "kolophon_test").anpassen("probe") == {"verkauf": ["gruppe"]}
    assert not spark.aenderungen()


def test_anpassen_ohne_schema_hat_nichts_zu_tun():
    """Eine angelegte Sammlung, für die noch nie ein Lauf durchging."""
    spark = MitTabellen({}, schema_da=False)
    speicher = SparkSpeicher(spark, "kolophon_test")
    assert speicher.anpassen("probe") == {} and speicher.unbekannte("probe") == {}
    assert not spark.sql_texte


def test_unbekannte_spalten_werden_genannt():
    """Mit ihnen scheitert jedes Schreiben dieses Stands (MERGE mit `UPDATE SET *` und `INSERT *`)."""
    spark = MitTabellen({"verkauf": [*_spalten("verkauf"), "spaeter"], "pakete": _spalten("pakete")})
    assert SparkSpeicher(spark, "kolophon_test").unbekannte("probe") == {"verkauf": ["spaeter"]}
    assert not spark.aenderungen()


def test_die_meldung_nennt_die_freigabe():
    spark = MitTabellen({"verkauf": _spalten("verkauf", "gruppe")})
    with pytest.raises(SchemaVeraltet, match="braucht im echten Bestand eine Freigabe"):
        SparkSpeicher(spark, "kolophon_test").anlegen("probe")


def test_anpassen_ergaenzt_nur_fehlende_freiwillige_spalten():
    spark = MitTabellen({"verkauf": _spalten("verkauf", "gruppe", "angenommen"),
                         "pakete": _spalten("pakete")})
    ergaenzt = SparkSpeicher(spark, "kolophon_test").anpassen("probe", ausfuehren=True)
    assert ergaenzt == {"verkauf": ["gruppe", "angenommen"]}
    assert spark.aenderungen() == [
        "ALTER TABLE `kolophon_test`.`probe`.`verkauf` ADD COLUMNS (`gruppe` STRING, "
        "`angenommen` BOOLEAN)"]


def test_anpassen_ergaenzt_nie_eine_pflichtspalte():
    spark = MitTabellen({"verkauf": _spalten("verkauf", "gruppe"),
                         "pakete": _spalten("pakete", "ereignis")})
    with pytest.raises(SchemaVeraltet, match="ereignis"):
        SparkSpeicher(spark, "kolophon_test").anpassen("probe", ausfuehren=True)
    assert not spark.aenderungen()
