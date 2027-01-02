import dataclasses
import fcntl
import json
import shutil

import pytest

from kolophon_betrieb import orte, verwalten
from kolophon_betrieb.fehler import Abgelehnt


class Welt:
    def __init__(self, systemd, uv):
        self.gemeldet = []
        self.hindernis = None
        self.im_weg = []
        self.geprueft = []
        self.wird_bereit = True
        self.welt = verwalten.Welt(
            systemd=systemd, uv=uv, melde=self.gemeldet.append, pruefe=self._pruefe,
            im_weg=lambda inst: self.im_weg, delegiere=self._delegiere, warte_bereit=lambda inst: self.wird_bereit)

    def _pruefe(self, inst, ordner, wechsel=True):
        if wechsel:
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
    vorher = (_units(systemctl), inst.datei.read_text())
    assert verwalten.aktualisieren(orte.lade(inst.ziel), w.welt) == 0
    assert "stop" not in systemctl.befehle() and "daemon-reload" not in systemctl.befehle()
    assert (_units(systemctl), inst.datei.read_text()) == vorher and "schon" in w.text().lower()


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


def _laeuft_aus(inst, commit, systemctl):
    namen = {inst.unit("umgebung"), inst.unit("server")}
    assert set(_units(systemctl)) == namen
    assert all(str(inst.programm(commit)) in t for t in _units(systemctl).values())
    assert systemctl.aktiv == namen and systemctl.eingeschaltet == namen


@pytest.mark.parametrize("befehl", ["daemon-reload", "enable", "start"])
def test_abgebrochener_wechsel_wird_beim_naechsten_aufruf_zu_ende_gebracht(inst, quelle, w, systemctl, befehl):
    _eingerichtet(inst, w)
    zweiter = quelle.neu("zweiter Stand", {"marke.txt": "zwei"})
    systemctl.scheitert = {befehl}
    with pytest.raises(Abgelehnt):
        verwalten.aktualisieren(orte.lade(inst.ziel), w.welt)

    systemctl.scheitert = set()
    systemctl.aufrufe.clear()
    assert verwalten.aktualisieren(orte.lade(inst.ziel), w.welt) == 0
    _laeuft_aus(inst, zweiter, systemctl)
    assert orte.lade(inst.ziel).voriger == quelle.commit
    if befehl == "daemon-reload":  # die Dateien stimmen schon, gelesen hat systemd sie noch nicht
        assert "daemon-reload" in systemctl.befehle()


@pytest.mark.parametrize("befehl", ["daemon-reload", "enable", "start"])
def test_abgebrochenes_einrichten_laesst_sich_wiederholen(inst, quelle, w, systemctl, befehl):
    systemctl.scheitert = {befehl}
    with pytest.raises(Abgelehnt):
        verwalten.einrichten(inst, w.welt)
    systemctl.scheitert = set()
    systemctl.aufrufe.clear()
    _eingerichtet(inst, w)
    _laeuft_aus(inst, quelle.commit, systemctl)
    assert "daemon-reload" in systemctl.befehle() or befehl != "daemon-reload"


def _dritter_dienst(inst, systemctl):
    """Wie von einem neueren Stand geschrieben, den der eigene nicht kennt."""
    name = inst.unit("ordner")
    (systemctl.ordner / name).write_text("[Unit]\n")
    daten = json.loads(inst.datei.read_text())
    daten["units"] = [*daten["units"], name]
    daten["kommt_erst_spaeter"] = {"x": 1}
    inst.datei.write_text(json.dumps(daten))
    systemctl.aktiv.add(name)
    systemctl.eingeschaltet.add(name)
    return name


def test_wechsel_nimmt_unbekannte_dienste_weg_und_behaelt_unbekannte_angaben(inst, quelle, w, systemctl):
    _eingerichtet(inst, w)
    erster = quelle.commit
    zweiter = quelle.neu("zweiter Stand", {"marke.txt": "zwei"})
    verwalten.aktualisieren(orte.lade(inst.ziel), w.welt)
    dritter = _dritter_dienst(inst, systemctl)

    assert verwalten.zurueck(orte.lade(inst.ziel), w.welt) == 0
    _laeuft_aus(inst, erster, systemctl)  # ohne den dritten
    daten = json.loads(inst.datei.read_text())
    assert dritter not in daten["units"] and daten["kommt_erst_spaeter"] == {"x": 1}
    assert zweiter == daten["voriger"]


def test_entfernen_nimmt_auch_unbekannte_dienste_weg(inst, w, systemctl):
    _eingerichtet(inst, w)
    _dritter_dienst(inst, systemctl)
    assert verwalten.entfernen(orte.lade(inst.ziel), w.welt) == 0
    assert _units(systemctl) == {} and not systemctl.aktiv and not systemctl.eingeschaltet


def test_zurueck_prueft_wie_aktualisieren(inst, quelle, w, systemctl):
    _eingerichtet(inst, w)
    zweiter = quelle.neu("zweiter Stand", {"marke.txt": "zwei"})
    verwalten.aktualisieren(orte.lade(inst.ziel), w.welt)
    w.hindernis, w.geprueft[:] = "Die Tabellen haben Spalten, die dieser Stand nicht kennt", []
    assert verwalten.zurueck(orte.lade(inst.ziel), w.welt) == 1
    assert w.geprueft == [quelle.commit] and orte.lade(inst.ziel).aktuell == zweiter


def test_einrichten_sagt_am_ende_was_ansteht(inst, w):
    w.hindernis = "Eine Migration der Datenbank steht an"
    _eingerichtet(inst, w)
    assert w.gemeldet[-1] == w.hindernis


def test_einrichten_sagt_wenn_sich_noch_nichts_pruefen_laesst(inst, w):
    w.wird_bereit, w.hindernis = False, "darf nicht erscheinen"
    _eingerichtet(inst, w)
    assert "prüfen" in w.gemeldet[-1] and "status" in w.gemeldet[-1]
    assert "darf nicht erscheinen" not in w.text()


def test_einrichten_meldet_andere_variablen_statt_sie_still_zu_uebergehen(inst, w):
    _eingerichtet(inst, w)
    anders = dataclasses.replace(inst, variablen=inst.variablen | {"KOLOPHON_TEST_PG_PORT": "1"})
    _eingerichtet(anders, w)
    assert "KOLOPHON_TEST_PG_PORT" in w.text() and "entfernen" in w.text()
    assert "KOLOPHON_TEST_PG_PORT" not in orte.lade(inst.ziel).variablen


def test_einrichten_prueft_die_angaben_vor_allem_anderen(inst, w, uv):
    for falsch in (dataclasses.replace(inst, name="Mit Leerraum"),
                   dataclasses.replace(inst, wurzel=inst.ziel / "data")):
        with pytest.raises(Abgelehnt):
            verwalten.einrichten(falsch, w.welt)
    assert not inst.ziel.exists() and not uv.aufrufe


def test_entfernen_prueft_die_gespeicherten_angaben(inst, w):
    _eingerichtet(inst, w)
    inst.wurzel.mkdir(parents=True, exist_ok=True)
    falsch = dataclasses.replace(orte.lade(inst.ziel), wurzel=inst.ziel / "data")
    datei = falsch.wurzel / "bestand"
    datei.parent.mkdir(parents=True)
    datei.write_text("bleibt")
    with pytest.raises(Abgelehnt):
        verwalten.entfernen(falsch, w.welt)
    assert datei.read_text() == "bleibt"


@pytest.mark.parametrize("befehl", ["einrichten", "aktualisieren", "zurueck", "entfernen"])
def test_nur_ein_aufruf_zugleich(inst, quelle, w, befehl):
    _eingerichtet(inst, w)
    quelle.neu("zweiter Stand", {"marke.txt": "zwei"})
    verwalten.aktualisieren(orte.lade(inst.ziel), w.welt)
    with (inst.ziel / "sperre").open("w") as datei:
        fcntl.flock(datei, fcntl.LOCK_EX)
        with pytest.raises(Abgelehnt, match="anderer Aufruf"):
            getattr(verwalten, befehl)(inst if befehl == "einrichten" else orte.lade(inst.ziel), w.welt)


def test_abgebrochenes_entfernen_laesst_sich_wiederholen(inst, w, systemctl, monkeypatch):
    _eingerichtet(inst, w)
    echt = shutil.rmtree

    def bricht_ab(pfad, *args, **kwargs):
        raise OSError("mitten drin abgebrochen")

    monkeypatch.setattr(shutil, "rmtree", bricht_ab)
    with pytest.raises(OSError):
        verwalten.entfernen(orte.lade(inst.ziel), w.welt)
    assert orte.lade(inst.ziel) is not None
    monkeypatch.setattr(shutil, "rmtree", echt)
    assert verwalten.entfernen(orte.lade(inst.ziel), w.welt) == 0
    assert not inst.ziel.exists()


def test_entfernen_laesst_daten_in_der_kopie_liegen(inst, quelle, w):
    """Etwa aus einem Aufruf der Kopie ohne --wurzel."""
    _eingerichtet(inst, w)
    datei = inst.programm(quelle.commit) / "data" / "echt" / "bestand"
    datei.parent.mkdir(parents=True)
    datei.write_text("bleibt")
    assert verwalten.entfernen(orte.lade(inst.ziel), w.welt) == 0
    assert datei.read_text() == "bleibt" and str(inst.programm(quelle.commit) / "data") in w.text()
    assert orte.lade(inst.ziel) is None and not (inst.programm(quelle.commit) / "marke.txt").exists()
    _eingerichtet(inst, w)  # die Reste stehen dem nicht im Weg
    assert datei.read_text() == "bleibt"


@pytest.mark.parametrize("befehl", ["daemon-reload", "enable", "start"])
def test_abgebrochenes_zurueck_wird_zu_ende_gebracht_und_springt_nicht_wieder_vor(inst, quelle, w, systemctl, befehl):
    _eingerichtet(inst, w)
    zweiter = quelle.neu("zweiter Stand", {"marke.txt": "zwei"})
    verwalten.aktualisieren(orte.lade(inst.ziel), w.welt)
    systemctl.scheitert = {befehl}
    with pytest.raises(Abgelehnt):
        verwalten.zurueck(orte.lade(inst.ziel), w.welt)

    systemctl.scheitert = set()
    w.hindernis = "lässt sich nicht prüfen, die Umgebung steht"
    assert verwalten.zurueck(orte.lade(inst.ziel), w.welt) == 0
    _laeuft_aus(inst, quelle.commit, systemctl)
    jetzt = orte.lade(inst.ziel)
    assert jetzt.voriger == zweiter and not jetzt.offen


def test_abgebrochenes_aktualisieren_auch_wenn_main_inzwischen_weiter_ist(inst, quelle, w, systemctl):
    _eingerichtet(inst, w)
    zweiter = quelle.neu("zweiter Stand", {"marke.txt": "zwei"})
    systemctl.scheitert = {"start"}
    with pytest.raises(Abgelehnt):
        verwalten.aktualisieren(orte.lade(inst.ziel), w.welt)
    dritter = quelle.neu("dritter Stand", {"marke.txt": "drei"})

    systemctl.scheitert = set()
    w.hindernis = "lässt sich nicht prüfen, die Umgebung steht"
    assert verwalten.aktualisieren(orte.lade(inst.ziel), w.welt) == 0
    _laeuft_aus(inst, zweiter, systemctl)
    assert orte.lade(inst.ziel).voriger == quelle.commit
    w.hindernis = None
    assert verwalten.aktualisieren(orte.lade(inst.ziel), w.welt) == 0
    _laeuft_aus(inst, dritter, systemctl)
