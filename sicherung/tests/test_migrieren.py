"""Vor einer Migration mit Daten entsteht je Sammlung eine geprüfte Sicherung."""
import pytest

from conftest import PASSWORT, fuelle, leer
from kolophon_sicherung import migrieren
from kolophon_sicherung.fehler import Abgelehnt
from kolophon_sicherung.sicherung import pruefe

NEU = ["0001_anfang.sql", "0002_neu.sql"]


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
