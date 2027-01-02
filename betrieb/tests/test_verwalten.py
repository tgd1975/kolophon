import dataclasses

import pytest

from kolophon_betrieb import orte, verwalten
from kolophon_betrieb.fehler import Abgelehnt


class Welt:
    def __init__(self, systemd, uv):
        self.gemeldet = []
        self.hindernis = None
        self.im_weg = []
        self.geprueft = []
        self.welt = verwalten.Welt(
            systemd=systemd, uv=uv, melde=self.gemeldet.append, pruefe=self._pruefe,
            im_weg=lambda inst: self.im_weg, delegiere=self._delegiere)

    def _pruefe(self, inst, ordner):
        self.geprueft.append(ordner.name)
        return self.hindernis

    def _delegiere(self, inst, commit):
        """Statt des Programms aus der Kopie dasselbe hier."""
        return verwalten.umschalten(orte.lade(inst.ziel), commit, self.welt)

    def text(self):
        return "\n".join(self.gemeldet)


@pytest.fixture
def w(systemd, uv):
    return Welt(systemd, uv)


def _units(systemctl):
    return {p.name: p.read_text() for p in systemctl.ordner.glob("*.service")}


def _eingerichtet(inst, w):
    assert verwalten.einrichten(inst, w.welt) == 0
    return orte.lade(inst.ziel)


def test_einrichten_legt_kopie_und_dienste_an(inst, quelle, w, systemctl):
    jetzt = _eingerichtet(inst, w)
    assert jetzt.aktuell == quelle.commit and jetzt.voriger is None
    namen = {inst.unit("umgebung"), inst.unit("server")}
    assert set(_units(systemctl)) == namen
    assert systemctl.eingeschaltet == namen and systemctl.aktiv == namen
    assert (inst.ziel / "aktuell").resolve() == inst.programm(quelle.commit)


def test_einrichten_zweimal_aendert_nichts(inst, quelle, w, systemctl, uv):
    _eingerichtet(inst, w)
    vorher = (_units(systemctl), inst.datei.read_text(), len(uv.aufrufe))
    quelle.neu("inzwischen auf main", {"marke.txt": "zwei"})
    systemctl.aufrufe.clear()

    jetzt = _eingerichtet(inst, w)
    assert (_units(systemctl), inst.datei.read_text(), len(uv.aufrufe)) == vorher
    assert "stop" not in systemctl.befehle() and "daemon-reload" not in systemctl.befehle()
    assert jetzt.aktuell == quelle.commit


def test_einrichten_mit_anderen_angaben_wird_abgelehnt(inst, w):
    _eingerichtet(inst, w)
    with pytest.raises(Abgelehnt, match="entfernen"):
        verwalten.einrichten(dataclasses.replace(inst, port=9999), w.welt)


def test_einrichten_sagt_was_im_weg_ist(inst, w):
    w.im_weg = ["Port 18765 ist belegt von kolophon-server (PID 7)."]
    _eingerichtet(inst, w)
    assert "Port 18765 ist belegt von kolophon-server (PID 7)." in w.text()


def test_aktualisieren_wechselt_und_zurueck_geht(inst, quelle, w, systemctl):
    erster = quelle.commit
    _eingerichtet(inst, w)
    zweiter = quelle.neu("zweiter Stand", {"marke.txt": "zwei"})
    systemctl.aufrufe.clear()

    assert verwalten.aktualisieren(orte.lade(inst.ziel), w.welt) == 0
    jetzt = orte.lade(inst.ziel)
    assert (jetzt.aktuell, jetzt.voriger) == (zweiter, erster)
    assert w.geprueft == [zweiter]
    befehle = systemctl.befehle()
    assert befehle.index("stop") < befehle.index("daemon-reload") < befehle.index("start")
    assert all(str(inst.programm(zweiter)) in t for t in _units(systemctl).values())

    assert verwalten.zurueck(jetzt, w.welt) == 0
    jetzt = orte.lade(inst.ziel)
    assert (jetzt.aktuell, jetzt.voriger) == (erster, zweiter)
    assert all(str(inst.programm(erster)) in t for t in _units(systemctl).values())


def test_aktualisieren_ohne_neuen_stand_tut_nichts(inst, w, systemctl):
    _eingerichtet(inst, w)
    systemctl.aufrufe.clear()
    assert verwalten.aktualisieren(orte.lade(inst.ziel), w.welt) == 0
    assert systemctl.befehle() == [] and "schon" in w.text().lower()


def test_anstehende_migration_haelt_den_wechsel_auf(inst, quelle, w, systemctl):
    _eingerichtet(inst, w)
    quelle.neu("mit Migration", {"marke.txt": "zwei"})
    vorher = _units(systemctl)
    w.hindernis = "Migration steht an: kolophon-sicherung migrieren --ziel <Ordner>"
    systemctl.aufrufe.clear()

    assert verwalten.aktualisieren(orte.lade(inst.ziel), w.welt) == 1
    assert "kolophon-sicherung" in w.text()
    assert orte.lade(inst.ziel).aktuell == quelle.commit
    assert _units(systemctl) == vorher and "stop" not in systemctl.befehle()


def test_vorbereitete_kopie_bleibt_bis_zum_naechsten_wechsel(inst, quelle, w):
    """Die Meldung zur Migration nennt Programme darin."""
    _eingerichtet(inst, w)
    neu = quelle.neu("mit Migration", {"marke.txt": "zwei"})
    w.hindernis = "Migration steht an"
    verwalten.aktualisieren(orte.lade(inst.ziel), w.welt)
    _eingerichtet(inst, w)
    assert inst.programm(neu).is_dir()


def test_zurueck_ohne_vorigen(inst, w):
    _eingerichtet(inst, w)
    with pytest.raises(Abgelehnt, match="voriger|vorigen"):
        verwalten.zurueck(orte.lade(inst.ziel), w.welt)


def test_entfernen_nimmt_dienste_und_kopie_aber_nie_daten(inst, w, systemctl):
    _eingerichtet(inst, w)
    datei = inst.wurzel / "test" / "bilder" / "bestand"
    datei.parent.mkdir(parents=True)
    datei.write_text("bleibt")

    assert verwalten.entfernen(orte.lade(inst.ziel), w.welt) == 0
    assert _units(systemctl) == {} and systemctl.eingeschaltet == set() and systemctl.aktiv == set()
    assert not inst.ziel.exists()
    assert datei.read_text() == "bleibt"


def test_entfernen_behaelt_die_kopie_wenn_nichts_endet(inst, w, systemctl):
    _eingerichtet(inst, w)
    systemctl.scheitert = {"disable"}
    with pytest.raises(Abgelehnt):
        verwalten.entfernen(orte.lade(inst.ziel), w.welt)
    assert inst.ziel.exists()
