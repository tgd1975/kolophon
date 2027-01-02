import dataclasses
import json
from pathlib import Path

import pytest

from kolophon_betrieb import orte
from kolophon_betrieb.fehler import Abgelehnt


def test_ziel_und_namen_leiten_sich_aus_dem_namen_ab():
    ziel = orte.standard_ziel("kolophon", {"HOME": "/h"})
    assert ziel == Path("/h/.local/share/kolophon/betrieb")
    assert orte.standard_ziel("kolophon-probe", {"HOME": "/h"}) != ziel
    assert orte.standard_ziel("kolophon", {"HOME": "/h", "KOLOPHON_BETRIEB": "/x/y"}) == Path("/x/y")


def test_dienste_tragen_den_namen(inst):
    assert inst.unit("umgebung") == "kolophon-probe-umgebung.service"
    assert inst.unit("server") == "kolophon-probe-server.service"


def test_gespeichert_und_wieder_gelesen(inst):
    assert orte.lade(inst.ziel) is None
    orte.speichere(dataclasses.replace(inst, aktuell="a" * 40))
    assert orte.lade(inst.ziel) == dataclasses.replace(inst, aktuell="a" * 40)


def test_keine_geheimnisse_in_den_einstellungen():
    env = {"MISTRAL_API_KEY": "geheim", "SPARK_CONNECT_AUTHENTICATE_TOKEN": "geheim", "PGPASSWORD": "geheim",
           "KOLOPHON_TEST_PG_PORT": "1", "KOLOPHON_ECHT_PG_PORT": "2", "JAVA_HOME": "/j", "HOME": "/h"}
    assert orte.variablen_fuer_die_dienste("test", env) == {"KOLOPHON_TEST_PG_PORT": "1", "JAVA_HOME": "/j"}


def test_fremder_ordner_wird_nicht_uebernommen(inst):
    inst.ziel.mkdir(parents=True)
    (inst.ziel / "etwas.txt").write_text("nicht von uns")
    with pytest.raises(Abgelehnt, match="nicht leer"):
        orte.pruefe(inst)


@pytest.mark.parametrize("was", ["ziel_in_daten", "daten_in_ziel", "ziel_im_repo"])
def test_programm_und_daten_liegen_getrennt(inst, was):
    """Sonst nähme `entfernen` Daten mit."""
    if was == "ziel_in_daten":
        inst = dataclasses.replace(inst, ziel=inst.wurzel / "betrieb")
    elif was == "daten_in_ziel":
        inst = dataclasses.replace(inst, wurzel=inst.ziel / "data")
    else:
        inst = dataclasses.replace(inst, ziel=inst.repo / "kopie")
    with pytest.raises(Abgelehnt):
        orte.pruefe(inst)


@pytest.mark.parametrize("zeichen", ["mit leer", "mit%s", "mit$x", 'mit"', "mit\\"])
def test_pfade_die_systemd_falsch_liest(inst, zeichen):
    with pytest.raises(Abgelehnt, match="Zeichen"):
        orte.pruefe(dataclasses.replace(inst, ziel=inst.ziel / zeichen))


@pytest.mark.parametrize("name", ["", "a b", "../x", "Gross", "-x"])
def test_name_der_dienste_ist_eng(inst, name):
    with pytest.raises(Abgelehnt, match="Name"):
        orte.pruefe(dataclasses.replace(inst, name=name))


@pytest.mark.parametrize("was", ["KOLOPHON_CONFIG", "KOLOPHON_CACHE"])
@pytest.mark.parametrize("wie", ["darin", "darum"])
def test_programm_und_zugangsdaten_liegen_getrennt(inst, was, wie):
    """`entfernen` nähme sie sonst mit."""
    pfad = inst.ziel / "x" if wie == "darin" else inst.ziel.parent
    if wie == "darum":
        inst = dataclasses.replace(inst, ziel=pfad / "betrieb")
    with pytest.raises(Abgelehnt, match="getrennte"):
        orte.pruefe(dataclasses.replace(inst, variablen=inst.variablen | {was: str(pfad)}))


def test_unbekannte_angaben_eines_anderen_stands_stoeren_nicht(inst):
    orte.speichere(inst)
    daten = json.loads(inst.datei.read_text())
    inst.datei.write_text(json.dumps(daten | {"kommt_erst_spaeter": [1]}))
    orte.speichere(orte.lade(inst.ziel))
    assert json.loads(inst.datei.read_text())["kommt_erst_spaeter"] == [1]
