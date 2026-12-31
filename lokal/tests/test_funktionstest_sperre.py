"""Nachgestellte Antworten greifen nur im Funktionstest gegen die Testumgebung, nie im Echtbetrieb."""
import pytest

from kolophon_lokal import einstellungen
from kolophon_lokal.funktionstest import sperre


@pytest.fixture
def test_umgebung(tmp_path):
    (tmp_path / sperre.MARKE).touch()
    e = einstellungen.lade("test", {}, wurzel=tmp_path / "a")
    return {sperre.VARIABLE: str(tmp_path), "KOLOPHON_KATALOG": e.katalog, "SPARK_REMOTE": e.spark_remote}


def test_ohne_die_variable_passiert_nichts():
    echt = einstellungen.lade("echt", {}, wurzel="/nirgends")
    assert sperre.arbeitsordner({"KOLOPHON_KATALOG": echt.katalog}) is None


def test_im_funktionstest_gegen_die_testumgebung(test_umgebung, tmp_path):
    assert sperre.arbeitsordner(test_umgebung) == tmp_path.resolve()
    sperre.pruefe_wurzel(tmp_path.resolve(), tmp_path / "a" / "test" / "bilder")


@pytest.mark.parametrize("name, wert", [
    ("KOLOPHON_KATALOG", einstellungen.lade("echt", {}, wurzel="/x").katalog),
    ("KOLOPHON_KATALOG", None),
    ("SPARK_REMOTE", einstellungen.lade("echt", {}, wurzel="/x").spark_remote),
    ("SPARK_REMOTE", "sc://databricks.invalid:443"),
    ("SPARK_REMOTE", None),
    (sperre.VARIABLE, ""),
    (sperre.VARIABLE, "relativ"),
    (sperre.VARIABLE, "/gibt/es/nicht"),
])
def test_alles_andere_wird_verweigert(test_umgebung, name, wert):
    env = {n: w for n, w in (test_umgebung | {name: wert}).items() if w is not None}
    with pytest.raises(sperre.Verweigert):
        sperre.arbeitsordner(env)


def test_ein_ordner_ohne_marke_wird_verweigert(test_umgebung, tmp_path):
    (tmp_path / sperre.MARKE).unlink()
    with pytest.raises(sperre.Verweigert):
        sperre.arbeitsordner(test_umgebung)


@pytest.mark.parametrize("wurzel", [None, "", "/", "bilder"])
def test_bilder_ausserhalb_des_arbeitsordners_werden_verweigert(tmp_path, wurzel):
    with pytest.raises(sperre.Verweigert):
        sperre.pruefe_wurzel(tmp_path.resolve(), wurzel)


def test_ein_anderer_port_laesst_sich_nicht_dazuerklaeren(test_umgebung):
    """Sonst zeigte die Variable auf einen beliebigen Spark, auch auf den des echten Bestands."""
    env = test_umgebung | {"KOLOPHON_TEST_SPARK_PORT": "15002", "SPARK_REMOTE": "sc://localhost:15002"}
    with pytest.raises(sperre.Verweigert):
        sperre.arbeitsordner(env)
