"""Senden und Abholen: Ablehnung, Störung, Neustart und fremde Bestände."""
import pytest

from nachgestellt import ANDERE, DRITTE, ISBN, Welt, daten, kasten, kennung
from kolophon_serienscan import versand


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
    assert zweiter.sende() == []  # an den neuen Bestand geht davon nichts
    assert zweiter.sitzung.rest() == {"wartend": 0, "zweifel": 0, "fremd": 2}


def test_ohne_server_sind_auch_die_zweifel_gezaehlt(tmp_path):
    fern = kasten()
    Welt(tmp_path, fern).start().lies(DRITTE)
    fern.weg = True
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    assert welt.sitzung.ansicht()["zweifel_offen"] == 1


def test_geht_die_antwort_verloren_kommt_nichts_doppelt_an(welt):
    welt.fern.verliert = True
    welt.lies(ISBN)
    assert len(welt.sende()) == 1
    assert welt.sitzung.ansicht()["wartend"] == 1
    welt.fern.verliert = False
    assert len(welt.sende()) == 1
    assert welt.sitzung.ansicht()["wartend"] == 0


@pytest.mark.parametrize("status", [401, 413, 500, 503])
def test_antwortet_der_server_mit_einem_fehler_wartet_alles(welt, status):
    welt.lies(ISBN)
    welt.fern.fehlerstatus = status
    welt.sitzung.sende()
    assert not welt.sitzung.verbinde()
    ansicht = welt.sitzung.ansicht()
    assert ansicht["wartend"] == 1 and ansicht["server_hinweis"]

    welt.fern.fehlerstatus = None
    welt.sitzung.auffrischen()
    assert len(welt.fern.ereignisse) == 1
    assert welt.sitzung.ansicht()["server_hinweis"] is None


def test_war_der_server_beim_start_weg_wird_spaeter_verbunden(tmp_path):
    fern = kasten()
    fern.weg = True
    welt = Welt(tmp_path, fern)
    welt.sitzung.auffrischen()
    fern.weg = False
    welt.sitzung.auffrischen()
    assert welt.sitzung.ansicht()["kaesten"]


def test_ein_scan_weckt_das_senden(welt):
    assert not welt.sitzung.neues.is_set()
    welt.lies(ISBN)
    assert welt.sitzung.neues.is_set()


def test_mehr_als_ein_stapel_wird_ganz_gesendet(welt, monkeypatch):
    monkeypatch.setattr(versand, "_JE_STAPEL", 1)
    welt.lies(ISBN)
    welt.lies(ANDERE)
    assert len(welt.sende()) == 2
