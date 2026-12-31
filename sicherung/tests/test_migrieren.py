"""Vor einer Migration mit Daten entsteht je Sammlung eine geprüfte Sicherung."""
import fcntl

import pytest

from conftest import PASSWORT, fuelle, leer
from kolophon_sicherung import migrieren
from kolophon_sicherung.fehler import Abgelehnt
from kolophon_sicherung.sicherung import pruefe

NEU = ["0001_anfang.sql", "0002_neu.sql"]


def _frei(u, sammlung) -> bool:
    with open(u.orte.sammlung(sammlung) / ".lauf.lock", "a") as datei:
        try:
            fcntl.flock(datei, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True


@pytest.fixture
def alt(quelle):
    fuelle(quelle, "regal")
    quelle.datenbank.programm = list(NEU)
    return quelle


def laufe(u, ziel=..., passwort=lambda: PASSWORT):
    return migrieren.migrieren(u.orte, u.tabellen, u.datenbank, u.ziel if ziel is ... else ziel,
                               passwort)


def test_erst_sichern_dann_migrieren_in_derselben_sperre(alt):
    gesehen = []
    echt = alt.datenbank.migriere

    def migriere():
        assert not _frei(alt, "probe-a") and not _frei(alt, "regal")  # keine Pipeline daneben
        gesehen.append((alt.datenbank.gesperrt_gerade, sorted(p.name[:5] for p in alt.ziel.iterdir())))
        return echt()

    alt.datenbank.migriere = migriere
    assert laufe(alt) == ["0002_neu.sql"]
    assert gesehen == [(True, ["probe", "regal"])]
    for datei in alt.ziel.iterdir():
        # die Sicherung stammt vom Stand davor
        assert pruefe(datei, PASSWORT).verzeichnis["datenbank"]["migrationen"] == NEU[:1]


def test_ohne_ziel_wird_nicht_migriert(alt):
    with pytest.raises(Abgelehnt, match="--ziel"):
        laufe(alt, ziel=None)
    assert alt.datenbank.angewendet == NEU[:1]


def test_scheitert_die_sicherung_wird_nicht_migriert(alt):
    def kaputt(schema, tabelle):
        raise RuntimeError("weg")

    alt.tabellen.lesen = kaputt
    with pytest.raises(RuntimeError):
        laufe(alt)
    assert alt.datenbank.angewendet == NEU[:1]


def test_ohne_daten_ohne_sicherung(tmp_path):
    u = leer(tmp_path, programm=NEU)
    assert laufe(u, ziel=None, passwort=None) == NEU
    assert laufe(u, ziel=None, passwort=None) == []  # nichts steht an


def test_das_passwort_wird_vor_den_sperren_gefragt(alt):
    gesehen = []

    def passwort():
        gesehen.append((alt.datenbank.gesperrt_gerade, _frei(alt, "probe-a")))
        return PASSWORT

    assert laufe(alt, passwort=passwort) == ["0002_neu.sql"] and gesehen == [(False, True)]


def test_kommen_erst_jetzt_daten_dazu_wird_nicht_migriert(alt):
    """Beim ersten Blick war nichts da, unter der Sperre schon."""
    alt.datenbank.hat_daten = lambda: False
    with pytest.raises(Abgelehnt, match="noch einmal"):
        laufe(alt)
    assert alt.datenbank.angewendet == NEU[:1] and list(alt.ziel.iterdir()) == []


def test_entsteht_dazwischen_eine_sammlung_wird_nicht_migriert(alt):
    """Zwischen dem Auflisten und der Sperre: Für sie hält niemand die Pipeline auf."""
    echt, aufrufe = alt.datenbank.sammlungen, []

    def sammlungen():
        aufrufe.append(None)
        return echt()[:-1] if len(aufrufe) == 1 else echt()

    alt.datenbank.sammlungen = sammlungen
    with pytest.raises(Abgelehnt, match="noch einmal"):
        laufe(alt)
    assert alt.datenbank.angewendet == NEU[:1] and list(alt.ziel.iterdir()) == []
