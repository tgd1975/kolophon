"""Ein neues Passwort braucht 12 Zeichen; beim Lesen zählt nur, ob es stimmt."""
import io

import pytest

from conftest import fuelle, leer, schreibe
from kolophon_sicherung import cli, migrieren
from kolophon_sicherung.fehler import Abgelehnt
from test_wiederherstellen import zurueck

ELF, ZWOELF = "elf Zeichen", "zwölf zeichn"
HINWEIS = "mindestens 12 Zeichen.*Wörter oder ein Passwortmanager"


def test_beim_sichern(quelle):
    assert len(ELF) == 11 and len(ZWOELF) == 12
    with pytest.raises(Abgelehnt, match=HINWEIS):
        quelle.sichere(passwort=ELF)
    assert list(quelle.ziel.iterdir()) == []
    quelle.sichere(passwort=ZWOELF)


def test_beim_migrieren(tmp_path):
    u = fuelle(leer(tmp_path / "alt", programm=("0001_anfang.sql", "0002_neu.sql"),
                    angewendet=("0001_anfang.sql",)))
    with pytest.raises(Abgelehnt, match=HINWEIS):
        migrieren.migrieren(u.orte, u.tabellen, u.datenbank, u.ziel, lambda: ELF)
    assert u.datenbank.angewendet == ["0001_anfang.sql"] and list(u.ziel.iterdir()) == []


@pytest.mark.parametrize("befehl", ["sichern", "migrieren"])
def test_auch_ueber_die_standardeingabe(befehl, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO(ELF + "\n"))
    with pytest.raises(Abgelehnt, match=HINWEIS):
        cli._passwort(neu=True)


def test_nie_beim_lesen(quelle, neu, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("kurz\n"))
    assert cli._passwort() == "kurz"
    with pytest.raises(Abgelehnt, match="nicht entschlüsseln"):
        zurueck(neu, quelle.sichere(), passwort="kurz")
