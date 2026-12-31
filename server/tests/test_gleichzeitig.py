"""Zwei Anfragen mit derselben Kennung zugleich: Die zweite übersieht die erste beim
Nachsehen. Nachgestellt, indem das Nachsehen einmal nichts findet."""
from dataclasses import replace

import pytest

import daten
from conftest import lege_bild_hoch, schliesse_ab, sende
from tabellendaten import verkauf


def uebersehen(monkeypatch, speicher, methode, ergebnis=lambda echt: None):
    """Der nächste Aufruf sieht den Stand von vorher, alle weiteren den echten."""
    echt = getattr(speicher, methode)
    offen = [True]

    def einmal(*argumente):
        wert = echt(*argumente)
        if offen and offen.pop():
            return ergebnis(wert)
        return wert

    monkeypatch.setattr(speicher, methode, einmal)


@pytest.fixture
def angelegt(api):
    assert api.post("/v1/captures", json=daten.aufnahme()).status_code == 201
    return api


def code(antwort):
    return antwort.status_code, antwort.json()["fehler"]["code"]


def test_aufnahme(welt, angelegt, monkeypatch):
    uebersehen(monkeypatch, welt.speicher, "aufnahme")
    antwort = angelegt.post("/v1/captures", json=daten.aufnahme(art="buch"))
    assert code(antwort) == (409, "konflikt")


def test_bild(welt, angelegt, monkeypatch):
    assert lege_bild_hoch(angelegt, 1).status_code == 201
    uebersehen(monkeypatch, welt.speicher, "bild")
    antwort = lege_bild_hoch(angelegt, 2, name="bild1")
    assert code(antwort) == (409, "konflikt")
    assert welt.speicher.bild("probe-a", daten.kennung("bild1")).sha256 == daten.pruefsumme(
        daten.bild(1))


def test_abschluss(welt, angelegt, monkeypatch):
    lege_bild_hoch(angelegt, 1)
    assert schliesse_ab(angelegt).status_code == 200
    datei = welt.ordner() / "eingang" / f"{daten.kennung('aufnahme')}.json"
    vorher = datei.read_bytes()
    uebersehen(monkeypatch, welt.speicher, "aufnahme",
               lambda a: replace(a, abschluss=None, fertig=False))
    antwort = schliesse_ab(angelegt, abgeschlossen="2030-01-01T10:30:00Z")
    assert code(antwort) == (409, "konflikt")
    assert datei.read_bytes() == vorher


def status(wert):
    return daten.ereignis("status_geaendert", name="eins", exemplar=daten.kennung("e1"),
                          status=wert)


@pytest.mark.parametrize("zweites, erwartet", [
    ("spenden", ("bekannt", None)),
    ("antiquariat", ("abgelehnt", "inhalt_abweichend")),
], ids=["gleich", "anders"])
def test_ereignis(welt, api, monkeypatch, zweites, erwartet):
    welt.tabellen.schreibe("probe-a", "verkauf", verkauf("e1"))
    assert sende(api, status("spenden")) == [("angenommen", None)]
    datei = welt.ordner() / "ereignisse" / f"{daten.kennung('eins')}.json"
    vorher = datei.read_bytes()
    uebersehen(monkeypatch, welt.speicher, "ereignis")
    assert sende(api, status(zweites)) == [erwartet]
    assert datei.read_bytes() == vorher
