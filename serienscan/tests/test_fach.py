"""Fach antippen und scannen: wohin ein Buch kommt, was eine leere Sammlung ist, wo gesucht wird."""
import pytest

import nachgestellt
from nachgestellt import (
    ANDERE, DRITTE, ISBN, Server, Welt, ausgabe, daten, exemplar, kennung, plane, regal, regalkasten,
)
from kolophon_serienscan import abgleich
from kolophon_serienscan.sitzung import SitzungsFehler


def plan(fern):
    return plane(fern, regal(1, regalkasten("R1-A", faecher=("OBEN", "B1", "B2")),
                             regalkasten("R1-B", "B", 2)))


def scan(isbn, kasten="R1-A", boden="B1"):
    return ("isbn_gescannt", {"isbn": isbn, "standort": {"kasten": kasten, "boden": boden}})


def events(welt):
    return [d for d in daten(welt.sende()) if d[0] == "isbn_gescannt"]


@pytest.fixture
def welt(tmp_path):
    """Eine leere Sammlung mit Plan, Fach 1 im Kasten A ist gewählt."""
    welt = Welt(tmp_path / "daten", plan(Server()))
    welt.sitzung.verbinde()
    welt.sitzung.waehle("R1-A", None, "B1")
    return welt


def test_jede_isbn_legt_ein_neues_buch_an(welt):
    for isbn in (ISBN, ANDERE):
        m = welt.lies(isbn)
        assert (m["ton"], m["kopf"]) == ("ok", "Neues Buch")
    assert welt.zweifel == []
    assert events(welt) == [scan(ISBN), scan(ANDERE)]
    assert welt.gefragt == []
    assert welt.sitzung.ansicht()["zaehler"]["gescannt"] == 2


def test_dieselbe_isbn_noch_einmal_aendert_nichts(welt):
    welt.lies(ISBN)
    assert welt.lies(ISBN)["ton"] == "schon"
    assert events(welt) == [scan(ISBN)]
    assert welt.lies(ISBN)["ton"] == "schon"  # auch nach dem Senden


def test_alle_scans_gehoeren_ins_gewaehlte_fach(welt):
    welt.lies(ISBN)
    welt.sitzung.waehle("R1-A", None, "OBEN")
    welt.lies(ANDERE)
    welt.sitzung.waehle("R1-B", None, "B2")
    welt.lies(DRITTE)
    assert events(welt) == [scan(ISBN), scan(ANDERE, boden="OBEN"), scan(DRITTE, "R1-B", "B2")]
    stand = welt.sitzung.ansicht()
    assert (stand["ort"]["boden"], stand["ort"]["buchstabe"], stand["ort"]["name"]) == ("B2", "B", "Regal 1")
    assert (stand["ort"]["wohnung"], stand["ort"]["zimmer"]) == ("Wohnung 1", "Zimmer 1")


def test_das_fach_bleibt_nach_fertig_und_weiter(welt):
    welt.sitzung.fertig()
    welt.sitzung.weiter()
    welt.lies(ISBN)
    assert events(welt) == [scan(ISBN)]


def test_das_fach_wird_je_sammlung_gemerkt(welt):
    stand = welt.sitzung.ansicht()
    assert (stand["gemerkter_kasten"], stand["gemerktes_fach"]) == (["R1-A", None], "B1")


@pytest.mark.parametrize("kasten,boden", [("R1-A", None), ("R1-A", "B9"), ("K99", None), ("K99", "B1")])
def test_nur_ein_fach_aus_dem_plan(welt, kasten, boden):
    with pytest.raises(SitzungsFehler):
        welt.sitzung.waehle(kasten, None, boden)


def test_die_faecher_zaehlen_ihre_buecher(welt):
    welt.lies(ISBN)
    welt.lies(ANDERE)
    welt.sitzung.waehle("R1-A", None, "B2")
    welt.lies(DRITTE)
    assert welt.sitzung.ansicht()["zaehler"]["fach"] == 1
    (r,) = welt.sitzung.ansicht()["regale"]
    assert [(f["boden"], f["buecher"]) for f in r["kaesten"][0]["faecher"]] == [
        ("OBEN", 0), ("B1", 2), ("B2", 1)]


def test_eine_auswahl_behaelt_das_fach_ihres_buchs(welt):
    welt.sitzung.auswahl(frozenset({ISBN, ANDERE}), object())
    frage = welt.zweifel[0]["kennung"]
    welt.sitzung.waehle("R1-A", None, "B2")
    welt.sitzung.waehle_isbn(frage, ISBN)
    assert events(welt) == [scan(ISBN, boden="B1")]


def mit_fotos(tmp_path, **angaben):
    """Eine Sammlung mit einem fotografierten Buch in R1-B."""
    a = ausgabe(1, ISBN, "Das erste Buch")
    fern = plan(Server([exemplar(1, kasten="R1-B", ausgabe=a, **angaben)], [a]))
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    return welt


def test_mit_aufnahmen_wird_weiter_gefragt(tmp_path):
    welt = mit_fotos(tmp_path)
    welt.sitzung.waehle("R1-A", None, "B2")
    assert welt.lies(ANDERE)["ton"] == "zweifel"
    assert events(welt) == []
    (zweifel,) = welt.zweifel
    welt.sitzung.waehle("R1-A", None, "B1")
    welt.sitzung.klaere(zweifel["kennung"], "neu")
    assert events(welt) == [scan(ANDERE, boden="B2")]  # das Fach von damals


def test_ein_fotografiertes_buch_wird_zugeordnet_auch_aus_einem_anderen_fach(tmp_path):
    welt = mit_fotos(tmp_path, boden="B2")
    welt.sitzung.waehle("R1-B", None, "B1")
    assert welt.lies(ISBN)["ton"] == "ok"
    assert events(welt) == [("isbn_gescannt", {"isbn": ISBN, "exemplar": kennung(1)})]


def test_gesucht_wird_an_einer_stelle(tmp_path, monkeypatch):
    """Wird der Suchraum weiter, findet sich ein Buch an einem anderen Platz, statt neu zu entstehen."""
    welt = mit_fotos(tmp_path)
    welt.sitzung.waehle("R1-A", None, "B1")
    monkeypatch.setattr(welt.sitzung, "_suchraum", lambda ort: [("R1-A", None), ("R1-B", None)])
    assert welt.lies(ISBN)["ton"] == "ok"
    assert events(welt) == [("isbn_gescannt", {"isbn": ISBN, "exemplar": kennung(1)})]


# Raum


def test_mit_plan_wird_kein_raum_gesendet_oder_verglichen(tmp_path):
    a = ausgabe(1, ISBN, "Das erste Buch")
    fern = plan(Server(
        [exemplar(1, kasten="R1-B", raum="Alt", ausgabe=a),
         exemplar(2, kasten="K07", raum="Zimmer 8"), exemplar(3, kasten="K07", raum="Zimmer 9")], [a]))
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    ansicht = welt.sitzung.ansicht()
    assert [(k["kasten"], k["raum"], k["buecher"]) for k in ansicht["kaesten"]] == [("K07", None, 2)]
    welt.sitzung.waehle("K07", "Zimmer 8")  # ein alter Raum zählt nicht mehr
    assert welt.sitzung.ansicht()["kasten"] == {"kasten": "K07", "raum": None}
    welt.lies(DRITTE)
    welt.sitzung.klaere(welt.zweifel[0]["kennung"], "neu")
    welt.sitzung.waehle("R1-B", None, "B1")
    assert welt.lies(ISBN)["ton"] == "ok"
    assert events(welt) == [
        ("isbn_gescannt", {"isbn": DRITTE, "standort": {"kasten": "K07"}}),
        ("isbn_gescannt", {"isbn": ISBN, "exemplar": kennung(1)})]


def test_ohne_plan_bleibt_der_raum(tmp_path):
    welt = Welt(tmp_path, Server([exemplar(1, raum="Zimmer 8")]))
    welt.sitzung.verbinde()
    welt.sitzung.waehle("K01", "Zimmer 8")
    welt.lies(DRITTE)
    welt.sitzung.klaere(welt.zweifel[0]["kennung"], "neu")
    assert events(welt) == [scan_ohne_boden(DRITTE)]


def scan_ohne_boden(isbn):
    return ("isbn_gescannt", {"isbn": isbn, "standort": {"kasten": "K01", "raum": "Zimmer 8"}})


def test_nach_dem_lauf_der_pipeline_zaehlt_das_buch_einmal(welt):
    welt.lies(ISBN)
    welt.sende()
    neu = exemplar(1, kasten="R1-A", boden="B1", gescannt=ISBN, bild=None)
    welt.fern.exemplare = [{**neu, "aufnahme": None}]
    welt.fern.stand = "2027-01-01T11:00:00Z"
    welt.sitzung.verbinde()
    assert welt.sitzung.ansicht()["zaehler"]["gescannt"] == 1
    assert welt.lies(ISBN)["ton"] == "schon"
    assert welt.lies(ANDERE)["kopf"] == "Neues Buch"  # durch Scans bleibt sie ohne Aufnahmen
