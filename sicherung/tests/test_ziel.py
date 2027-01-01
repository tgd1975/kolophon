"""Was am Ziel oder zwischen mehreren Sicherungen nicht passt."""
import pytest

from conftest import PASSWORT, fuelle, leer
from kolophon_sicherung import wiederherstellen
from kolophon_sicherung.fehler import Abgelehnt
from test_wiederherstellen import unberuehrt, zurueck

NEU = ["0001_anfang.sql", "0002_neu.sql"]


def test_neuere_datenbank_am_ziel(quelle, neu):
    datei = quelle.sichere()
    neu.datenbank.programm = list(NEU)
    neu.datenbank.angewendet = list(NEU)
    with pytest.raises(Abgelehnt, match="ist neuer als die der Sicherung"):
        zurueck(neu, datei)
    assert unberuehrt(neu)


def test_sicherungen_von_verschiedenen_staenden_der_datenbank(quelle, neu):
    fuelle(quelle, "regal")
    alt = quelle.sichere("probe-a")
    quelle.datenbank.angewendet = list(NEU)
    jung = quelle.sichere("regal")
    neu.datenbank.programm = list(NEU)
    with pytest.raises(Abgelehnt, match="verschiedenen Ständen"):
        zurueck(neu, alt, jung)
    assert unberuehrt(neu)
