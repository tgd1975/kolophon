"""Fach antippen und scannen: wohin ein Buch kommt, was eine leere Sammlung ist, wo gesucht wird."""
import pytest

import nachgestellt
from nachgestellt import (
    ANDERE, DRITTE, ISBN, Server, Welt, ausgabe, daten, exemplar, kennung, meldung, plane, regal, regalkasten,
)
from kolophon_core.hefte import Kennzeichen
from kolophon_serienscan import abgleich
from kolophon_serienscan.sitzung import SitzungsFehler


def plan(fern):
    return plane(fern, regal(1, regalkasten("R1-A", faecher=("OBEN", "B1", "B2")),
                             regalkasten("R1-B", "B", 2)))


def scan(isbn, kasten="R1-A", boden="B1", **mehr):
    return ("isbn_gescannt", {"isbn": isbn, "standort": {"kasten": kasten, "boden": boden}, **mehr})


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


def test_in_einem_kasten_mit_fotos_wird_weiter_gefragt(tmp_path):
    welt = mit_fotos(tmp_path)
    welt.sitzung.waehle("R1-B", None, "B2")
    assert welt.lies(ANDERE)["ton"] == "zweifel"
    assert events(welt) == []
    (zweifel,) = welt.zweifel
    welt.sitzung.waehle("R1-B", None, "B1")
    welt.sitzung.klaere(zweifel["kennung"], "neu")
    assert events(welt) == [scan(ANDERE, "R1-B", "B2", eigenes_buch=True)]  # das Fach von damals


def test_ein_kasten_ohne_fotos_legt_auch_neben_fotografierten_neue_buecher_an(tmp_path):
    welt = mit_fotos(tmp_path)
    welt.sitzung.waehle("R1-A", None, "B2")
    assert welt.lies(ANDERE)["kopf"] == "Neues Buch"
    assert events(welt) == [scan(ANDERE, boden="B2")]


def test_kennt_ein_anderer_kasten_die_isbn_wird_gefragt(tmp_path):
    """Das Buch ist vielleicht umgestellt."""
    welt = mit_fotos(tmp_path)
    welt.sitzung.waehle("R1-A", None, "B1")
    assert welt.lies(ISBN)["ton"] == "zweifel"
    assert events(welt) == []


def test_auch_eine_eben_erst_in_einen_anderen_kasten_gescannte_wird_gefragt(welt):
    welt.lies(ISBN)
    welt.sitzung.waehle("R1-B", None, "B1")
    assert welt.lies(ISBN)["ton"] == "zweifel"
    welt.sitzung.klaere(welt.zweifel[0]["kennung"], "neu")  # ein zweites Exemplar
    assert events(welt) == [scan(ISBN), scan(ISBN, "R1-B", "B1", eigenes_buch=True)]


def test_neues_buch_ist_eine_ausdrueckliche_wahl_das_automatische_nicht(welt):
    """Vertrag, „Umgestellt oder doppelt“, Regel 11: Gewählt legt der Server ein eigenes Buch an, ohne
    anderswo zu suchen."""
    welt.lies(ISBN)
    welt.sitzung.waehle("R1-B", None, "B1")
    welt.lies(ISBN)
    welt.sitzung.klaere(welt.zweifel[0]["kennung"], "neu")
    von_selbst, gewaehlt = [d for _, d in events(welt)]
    assert "eigenes_buch" not in von_selbst
    assert gewaehlt["eigenes_buch"] is True


def _frage_am_schluss(welt):
    welt.sitzung.fertig()
    (zweifel,) = welt.zweifel
    return zweifel


def test_steht_die_isbn_anderswo_nennt_die_frage_den_ort(welt):
    welt.lies(ISBN)
    welt.sitzung.waehle("R1-B", None, "B1")
    welt.lies(ISBN)
    assert _frage_am_schluss(welt)["anderswo"] == "Kasten A, Fach 1 (Regal 1)"


def test_obenauf_heisst_im_ort_auch_so(welt):
    welt.sitzung.waehle("R1-A", None, "OBEN")
    welt.lies(ISBN)
    welt.sitzung.waehle("R1-B", None, "B1")
    welt.lies(ISBN)
    assert _frage_am_schluss(welt)["anderswo"] == "Kasten A, obenauf (Regal 1)"


@pytest.mark.parametrize("raum, ort", [(None, "Kasten K01, Boden B1"),
                                       ("Zimmer 9", "Kasten K01 (Zimmer 9), Boden B1")])
def test_ohne_plan_nennt_die_frage_die_kennung(tmp_path, raum, ort):
    a = ausgabe(1, ISBN, "Das erste Buch")
    welt = Welt(tmp_path, Server([exemplar(1, ausgabe=a, raum=raum), exemplar(2, kasten="K02")], [a]))
    welt.start("K02")
    welt.lies(ISBN)
    assert _frage_am_schluss(welt)["anderswo"] == ort


def test_ein_blosser_vorschlag_anderswo_ist_kein_ort(tmp_path):
    """„Steht schon“ heißt gescannt oder als Ausgabe eingetragen, nicht eine von mehreren möglichen."""
    e = exemplar(1)
    fern = Server([e, exemplar(2, kasten="K02")], meldungen=[meldung(e, vorschlaege=[ausgabe(1, ISBN)])])
    welt = Welt(tmp_path, fern)
    welt.start("K02")
    welt.lies(ISBN)
    zweifel = _frage_am_schluss(welt)
    assert zweifel["anderswo"] is None and zweifel["kandidaten"] == []


def test_ohne_das_buch_anderswo_bleibt_die_frage_wie_sie_war(tmp_path):
    welt = mit_fotos(tmp_path)
    welt.sitzung.waehle("R1-B", None, "B1")
    welt.lies(ANDERE)
    assert _frage_am_schluss(welt)["anderswo"] is None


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
        ("isbn_gescannt", {"isbn": DRITTE, "standort": {"kasten": "K07"}, "eigenes_buch": True}),
        ("isbn_gescannt", {"isbn": ISBN, "exemplar": kennung(1)})]


def test_ohne_plan_bleibt_der_raum(tmp_path):
    welt = Welt(tmp_path, Server([exemplar(1, raum="Zimmer 8")]))
    welt.sitzung.verbinde()
    welt.sitzung.waehle("K01", "Zimmer 8")
    welt.lies(DRITTE)
    welt.sitzung.klaere(welt.zweifel[0]["kennung"], "neu")
    assert events(welt) == [scan_ohne_boden(DRITTE)]


def scan_ohne_boden(isbn):
    return ("isbn_gescannt", {"isbn": isbn, "standort": {"kasten": "K01", "raum": "Zimmer 8"},
                              "eigenes_buch": True})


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


def test_eine_frage_von_vor_dem_plan_sendet_keinen_raum(tmp_path):
    fern = Server([exemplar(1, kasten="K01", raum="Zimmer 8")])
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    welt.sitzung.waehle("K01", "Zimmer 8")
    welt.lies(DRITTE)
    plane(fern, regal(1, regalkasten("R1-A")))
    welt.sitzung.zur_wahl()
    welt.sitzung.verbinde()
    welt.sitzung.waehle("K01", None)
    welt.sitzung.klaere(welt.zweifel[0]["kennung"], "neu")
    assert events(welt) == [
        ("isbn_gescannt", {"isbn": DRITTE, "standort": {"kasten": "K01"}, "eigenes_buch": True})]


# Was je Kasten offen ist


def test_die_zeichnung_zeigt_was_je_kasten_offen_ist(tmp_path):
    welt = mit_fotos(tmp_path)
    welt.sitzung.waehle("R1-B", None, "B1")
    welt.lies(ANDERE)
    welt.sitzung.heft(Kennzeichen("issn", "00000000"))
    welt.sitzung.zur_wahl()
    a, b = welt.sitzung.ansicht()["regale"][0]["kaesten"]
    assert (a["zweifel"], a["hefte"], a["ohne_scan"]) == (0, 0, 0)
    assert (b["zweifel"], b["hefte"], b["ohne_scan"]) == (1, 1, 1)


def test_am_schluss_fuehrt_ein_weg_zu_den_fragen_anderer_kaesten(tmp_path):
    welt = mit_fotos(tmp_path)
    welt.sitzung.waehle("R1-B", None, "B2")
    welt.lies(ANDERE)
    welt.sitzung.waehle("R1-A", None, "B1")
    welt.sitzung.fertig()
    andere = welt.sitzung.ansicht()["andere_fragen"]
    assert andere == [{"kasten": "R1-B", "raum": None, "name": "Kasten B · Regal 1", "zahl": 1}]

    welt.sitzung.zeige_fragen("R1-B", None)
    stand = welt.sitzung.ansicht()
    assert stand["phase"] == "abschluss" and stand["andere_fragen"] == []
    assert (stand["ort"]["buchstabe"], stand["ort"]["boden"]) == ("B", None)
    (zweifel,) = stand["zweifel"]
    welt.sitzung.klaere(zweifel["kennung"], "neu")
    assert events(welt) == [scan(ANDERE, "R1-B", "B2", eigenes_buch=True)]
    welt.sitzung.weiter()  # ohne Fach wird nicht gescannt
    assert welt.sitzung.ansicht()["phase"] == "wahl"


def test_den_fragen_eines_kastens_ohne_fragen_fuehrt_nichts_nach(welt):
    welt.sitzung.fertig()
    for kasten in ("R1-B", "K99"):
        with pytest.raises(SitzungsFehler):
            welt.sitzung.zeige_fragen(kasten, None)
