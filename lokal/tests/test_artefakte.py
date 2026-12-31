import hashlib
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

from kolophon_lokal import artefakte, docker, versionen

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


def test_netzausfall_beim_laden_nennt_die_datei_und_behaelt_nichts(tmp_path):
    def reisst_ab(url, ziel):
        ziel.write_bytes(b"halb")
        raise OSError("Network is unreachable")

    with pytest.raises(artefakte.DownloadFehler, match="a-1.jar.*Network is unreachable"):
        artefakte.beschaffe([_artefakt(b"ganz")], tmp_path, holen=reisst_ab)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("image", [versionen.UNITY_CATALOG_IMAGE, versionen.POSTGRES_IMAGE])
def test_images_sind_auf_den_inhalt_festgelegt(image):
    assert re.fullmatch(r"[a-z0-9./-]+:[a-z0-9.-]+@sha256:[0-9a-f]{64}", image)


def test_build_werkzeug_ist_genau_festgelegt():
    (anforderung,) = tomllib.loads((LOKAL / "pyproject.toml").read_text())["build-system"]["requires"]
    assert re.fullmatch(r"uv_build==\d+\.\d+\.\d+", anforderung)


def test_netzausfall_beim_image_wird_gemeldet(tmp_path, falscher_docker):
    d = falscher_docker()
    d.scheitert = {"image", "pull"}
    with pytest.raises(docker.DockerFehler, match="ließ sich nicht laden.*Netz nicht erreichbar"):
        docker.stelle_image_bereit(versionen.POSTGRES_IMAGE, tmp_path / "leer", d)


def test_image_wird_notfalls_mit_leerer_konfiguration_geladen(tmp_path):
    aufrufe = []

    def docker_mit_kaputtem_helfer(argumente, env=None):
        aufrufe.append((argumente[0], (env or {}).get("DOCKER_CONFIG")))
        return subprocess.CompletedProcess(argumente, 0 if env else 1, "", "credential helper fehlt")

    docker.stelle_image_bereit(versionen.POSTGRES_IMAGE, tmp_path / "leer", docker_mit_kaputtem_helfer)
    assert aufrufe == [("image", None), ("pull", None), ("pull", str(tmp_path / "leer"))]
    assert list((tmp_path / "leer").iterdir()) == []
