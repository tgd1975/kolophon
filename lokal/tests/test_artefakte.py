import hashlib
import tomllib
from pathlib import Path

import pytest

from kolophon_lokal import artefakte, versionen

LOKAL = Path(__file__).resolve().parents[1]


def test_pyproject_und_versionen_passen_zusammen():
    gruppen = tomllib.loads((LOKAL / "pyproject.toml").read_text())["dependency-groups"]
    assert f"pyspark[connect]=={versionen.SPARK}" in gruppen["spark"]


def test_jar_liste_ist_vollstaendig_und_passt_zu_den_versionen():
    spark = artefakte.liste("spark")
    uc = artefakte.liste("uc")
    namen = [a.name for a in spark]
    assert f"delta-spark_4.1_2.13-{versionen.DELTA}.jar" in namen
    assert f"unitycatalog-spark_4.1_2.13-{versionen.UNITY_CATALOG}.jar" in namen
    assert f"unitycatalog-server-{versionen.UNITY_CATALOG}.jar" in [a.name for a in uc]
    for gruppe in (spark, uc):
        assert len({a.name for a in gruppe}) == len(gruppe)
        assert all(len(a.sha256) == 64 for a in gruppe)


def test_spark_jars_verdoppeln_nichts_aus_pyspark():
    import pyspark

    vorhanden = {p.name for p in (Path(pyspark.__file__).parent / "jars").glob("*.jar")}
    assert not vorhanden & {a.name for a in artefakte.liste("spark")}


def _artefakt(inhalt, pfad="g/a/1/a-1.jar"):
    return artefakte.Artefakt(hashlib.sha256(inhalt).hexdigest(), pfad)


def test_laedt_und_prueft(tmp_path):
    aufrufe = []

    def holen(url, ziel):
        aufrufe.append(url)
        ziel.write_bytes(b"inhalt")

    a = _artefakt(b"inhalt")
    pfade = artefakte.beschaffe([a], tmp_path, holen=holen)
    assert [p.read_bytes() for p in pfade] == [b"inhalt"]
    assert aufrufe == [f"{versionen.MAVEN}/g/a/1/a-1.jar"]
    artefakte.beschaffe([a], tmp_path, holen=holen)
    assert len(aufrufe) == 1, "vorhandene, geprüfte Datei wird nicht neu geladen"


def test_beschaedigte_datei_wird_neu_geladen(tmp_path):
    (tmp_path / "a-1.jar").write_bytes(b"kaputt")
    artefakte.beschaffe([_artefakt(b"gut")], tmp_path, holen=lambda u, z: z.write_bytes(b"gut"))
    assert (tmp_path / "a-1.jar").read_bytes() == b"gut"


def test_falsche_pruefsumme_bricht_ab_und_behaelt_nichts(tmp_path):
    with pytest.raises(artefakte.PruefsummenFehler, match="a-1.jar"):
        artefakte.beschaffe([_artefakt(b"erwartet")], tmp_path, holen=lambda u, z: z.write_bytes(b"anders"))
    assert list(tmp_path.iterdir()) == []
