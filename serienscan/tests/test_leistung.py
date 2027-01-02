"""Das Energieprofil gilt nur, solange die Kamera läuft. Kein Test stellt am Rechner etwas um."""
import subprocess

import pytest

from kolophon_serienscan.leistung import Leistung


class Statt:
    """Startet statt `powerprofilesctl` einen harmlosen Befehl und merkt sich, was gewünscht war."""

    def __init__(self, *befehl):
        self.befehl, self.gewuenscht, self.laeufe = befehl or ("sleep", "60"), [], []

    def __call__(self, befehl, **optionen):
        self.gewuenscht.append(befehl)
        self.laeufe.append(subprocess.Popen(self.befehl, **optionen))
        return self.laeufe[-1]


def test_gilt_von_an_bis_aus():
    statt = Statt()
    leistung = Leistung("performance", statt)
    leistung.an()
    leistung.an()
    (lauf,) = statt.laeufe
    assert lauf.poll() is None
    assert statt.gewuenscht[0][:4] == ["powerprofilesctl", "launch", "-p", "performance"]
    leistung.aus()
    leistung.aus()
    assert lauf.returncode is not None
    leistung.an()
    assert len(statt.laeufe) == 2
    leistung.aus()


def test_haengt_am_programm_und_endet_mit_ihm():
    """`tail --pid` endet von selbst, auch wenn das Programm abstürzt."""
    statt = Statt()
    leistung = Leistung("performance", statt)
    leistung.an()
    leistung.aus()
    befehl = statt.gewuenscht[0]
    nummer = subprocess.Popen(["true"])
    nummer.wait()
    halter = [f"--pid={nummer.pid}" if teil.startswith("--pid=") else teil for teil in befehl[befehl.index("tail"):]]
    assert subprocess.run(halter, timeout=10).returncode == 0


def test_abgeschaltet_startet_es_nichts():
    statt = Statt()
    leistung = Leistung("", statt)
    leistung.an()
    leistung.aus()
    assert statt.laeufe == []


def test_ein_unbekanntes_profil_stoert_nicht():
    statt = Statt("false")
    leistung = Leistung("gibt-es-nicht", statt)
    leistung.an()
    statt.laeufe[0].wait()
    leistung.aus()


def test_ohne_powerprofilesctl_geht_es_weiter():
    def fehlt(befehl, **optionen):
        raise FileNotFoundError

    leistung = Leistung("performance", fehlt)
    leistung.an()
    leistung.aus()


@pytest.mark.parametrize("ende", ["aus", "keine_kamera"])
def test_die_kamera_schaltet_es_ein_und_aus(aufbau, ende):
    statt = Statt()
    aufbau.betrieb._leistung = Leistung("performance", statt)
    aufbau.betrieb.an()
    (lauf,) = statt.laeufe
    if ende == "keine_kamera":  # abgezogen und neu versucht
        from kolophon_serienscan.kamera import KeineKamera

        def fehlt():
            raise KeineKamera("weg")

        aufbau.betrieb._oeffne = fehlt
        aufbau.betrieb._strom.aus = True
        aufbau.betrieb.an()
    else:
        aufbau.betrieb.aus()
    assert lauf.returncode is not None and len(statt.laeufe) == 1
