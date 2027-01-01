"""Senden und Abholen: Ablehnung, Störung, Neustart und fremde Bestände."""
import pytest

import nachgestellt
from nachgestellt import ANDERE, DRITTE, ISBN, Welt, daten, exemplar, kasten, kennung


def test_ein_neustart_verliert_nichts_und_macht_dort_weiter(tmp_path):
    fern = kasten()
    erster = Welt(tmp_path, fern).start()
    erster.lies(ISBN)
    erster.lies(DRITTE)
    fern.weg = True
    erster.sende()
    assert erster.sitzung.ansicht()["zaehler"]["wartend"] == 1
    assert "nicht erreichbar" in erster.sitzung.ansicht()["server_hinweis"]

    fern.weg = False
    zweiter = Welt(tmp_path, fern).start()
    assert zweiter.lies(ISBN)["ton"] == "schon"
    assert [z["isbn"] for z in zweiter.zweifel] == [DRITTE]
    assert daten(zweiter.sende()) == [("isbn_gescannt", {"isbn": ISBN, "exemplar": kennung(1)})]
    assert zweiter.sitzung.ansicht()["zaehler"]["wartend"] == 0
    assert zweiter.sitzung.ansicht()["server_hinweis"] is None

    # Auch nach dem Senden, bevor die Pipeline gelaufen ist, weiß ein neuer Lauf davon
    dritter = Welt(tmp_path, fern).start()
    assert dritter.lies(ISBN)["ton"] == "schon"


@pytest.mark.parametrize("grund,bleibt", [
    ("schema", False), ("vorgemerkt", False), ("zweck_falsch", False), ("isbn_ungueltig", False),
    ("inhalt_abweichend", False), ("zeit_falsch", True), ("geraet_falsch", True),
    ("sammlung_falsch", True)])
def test_ablehnung_wie_im_vertrag(welt, grund, bleibt):
    welt.lies(ISBN)
    welt.fern.ablehnen = grund
    welt.sende()
    ansicht = welt.sitzung.ansicht()
    assert ansicht["zaehler"]["wartend"] == int(bleibt)
    assert len(ansicht["abgelehnt"]) == int(not bleibt)
    if bleibt:
        assert ansicht["server_hinweis"]
        welt.fern.ablehnen = None
        assert len(welt.sende()) == 1


def test_eine_andere_sammlung_bekommt_nichts(tmp_path):
    fern = kasten()
    welt = Welt(tmp_path, fern).start()
    welt.lies(ISBN)
    fern.weg = True
    welt.sende()
    anderer = kasten()
    anderer.sammlung = "andere"
    zweiter = Welt(tmp_path, anderer).start()
    assert zweiter.sende() == []
    assert zweiter.lies(ISBN)["ton"] == "ok"


def test_ohne_server_steht_die_ursache_da(tmp_path):
    fern = kasten()
    fern.weg = True
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    ansicht = welt.sitzung.ansicht()
    assert ansicht["kaesten"] == [] and "nicht erreichbar" in ansicht["server_hinweis"]


def test_eintraege_anderer_sammlungen_werden_gezaehlt(tmp_path):
    erster = Welt(tmp_path, kasten()).start()
    erster.lies(ISBN)
    erster.lies(DRITTE)
    erster.fern.weg = True
    ohne_server = Welt(tmp_path, erster.fern)
    ohne_server.sitzung.verbinde()
    assert ohne_server.sitzung.ansicht()["wartend"] == 1  # auch ohne Server sichtbar
    assert ohne_server.sitzung.rest() == {"wartend": 1, "zweifel": 1, "fremd": 0}

    anderer = kasten()
    anderer.datenbestand = kennung(501)
    zweiter = Welt(tmp_path, anderer).start()
    assert zweiter.sitzung.ansicht()["fremd"] == 2
    assert zweiter.sitzung.rest() == {"wartend": 0, "zweifel": 0, "fremd": 2}


def test_ohne_server_sind_auch_die_zweifel_gezaehlt(tmp_path):
    fern = kasten()
    Welt(tmp_path, fern).start().lies(DRITTE)
    fern.weg = True
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    assert welt.sitzung.ansicht()["zweifel_offen"] == 1
