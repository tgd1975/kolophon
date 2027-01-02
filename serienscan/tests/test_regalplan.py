"""Regal von Hand anlegen und ändern: Kennungen, Vorschläge, Umstellen, Ablehnung."""
import pytest

import nachgestellt
from nachgestellt import Server, Welt, exemplar, kennung, plane, regal, regalkasten
from kolophon_serienscan.plan import Umstellen
from kolophon_serienscan.sitzung import SitzungsFehler


def fach(*boeden):
    return list(boeden)


def kasten(spalte=1, ebene=1, faecher=3, *, kasten=None, buchstabe=None, aufsatz=False, obenauf=False):
    """Ein Kasten im Entwurf: `None` heißt, die Kennung vergibt das Programm."""
    return {"kasten": kasten, "buchstabe": buchstabe, "spalte": spalte, "ebene": ebene, "aufsatz": aufsatz,
            "faecher": ["OBEN"] * obenauf + [None] * faecher}


def entwurf(*kaesten, regal=None, wohnung="Wohnung 1", zimmer="Zimmer 1", name="Regal 1"):
    return {"regal": regal, "wohnung": wohnung, "zimmer": zimmer, "name": name, "kaesten": list(kaesten)}


@pytest.fixture
def leer(tmp_path):
    """Eine leere Sammlung an einem Server, der Regalpläne kann."""
    welt = Welt(tmp_path / "daten", plane(Server()))
    welt.sitzung.verbinde()
    return welt


def angelegt(welt):
    return [e["daten"] for e in welt.sende() if e["art"] == "regal_beschrieben"]


def kaesten(daten):
    return [(k["kasten"], k["buchstabe"], k["spalte"], k["ebene"], k["aufsatz"],
             [f["boden"] for f in k["faecher"]]) for k in daten["kaesten"]]


def test_ein_regal_von_hand(leer):
    leer.sitzung.speichere_regal(entwurf(
        kasten(1, faecher=4, aufsatz=True), kasten(2, faecher=2, obenauf=True), kasten(2, 2, faecher=1)))
    (daten,) = angelegt(leer)
    assert (daten["wohnung"], daten["zimmer"], daten["name"]) == ("Wohnung 1", "Zimmer 1", "Regal 1")
    assert kaesten(daten) == [
        ("R1-A", "A", 1, 1, True, ["B1", "B2", "B3", "B4"]),
        ("R1-B", "B", 2, 1, False, ["OBEN", "B1", "B2"]),
        ("R1-C", "C", 2, 2, False, ["B1"])]


def test_es_steht_sofort_da_auch_ohne_server(leer):
    leer.fern.weg = True
    leer.sitzung.speichere_regal(entwurf(kasten()))
    (r,) = leer.sitzung.ansicht()["regale"]
    assert [k["kasten"] for k in r["kaesten"]] == ["R1-A"]
    assert leer.sitzung.ansicht()["wartend"] == 1
    leer.fern.weg = False
    leer.sende()
    assert leer.sitzung.ansicht()["wartend"] == 0
    assert [r["name"] for r in leer.sitzung.ansicht()["regale"]] == ["Regal 1"]
    assert leer.sitzung._versand.gesendet() == []  # der Plan des Servers zeigt es jetzt selbst


def test_ein_zweites_regal_zaehlt_weiter(leer):
    leer.sitzung.speichere_regal(entwurf(kasten()))
    leer.sitzung.speichere_regal(entwurf(kasten(), name="Regal 2", zimmer="Zimmer 2"))
    assert [kaesten(d)[0][0] for d in angelegt(leer)] == ["R1-A", "R2-A"]
    assert [r["zimmer"] for r in leer.sitzung.ansicht()["regale"]] == ["Zimmer 1", "Zimmer 2"]


def test_wohnungen_und_zimmer_werden_vorgeschlagen(tmp_path):
    fern = plane(Server([exemplar(1, raum="Zimmer 9")]), regal(1, regalkasten("R1-A")))
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    orte = welt.sitzung.ansicht()["orte"]
    assert orte["wohnungen"] == ["Wohnung 1"]
    assert orte["zimmer"] == [["Wohnung 1", "Zimmer 1"], [None, "Zimmer 9"]]


def test_ein_zimmer_ohne_regal_laesst_sich_eintippen(leer):
    leer.sitzung.speichere_regal(entwurf(kasten(), wohnung="  Wohnung 2 ", zimmer="Zimmer 5"))
    assert (angelegt(leer)[0]["wohnung"], angelegt(leer)[0]["zimmer"]) == ("Wohnung 2", "Zimmer 5")


@pytest.mark.parametrize("feld", ["wohnung", "zimmer", "name"])
def test_ohne_angabe_entsteht_nichts(leer, feld):
    with pytest.raises(SitzungsFehler):
        leer.sitzung.speichere_regal(entwurf(kasten(), **{feld: "  "}))
    assert leer.sende() == []


@pytest.mark.parametrize("kaesten_", [
    [], [kasten(1), kasten(1)], [kasten(1, faecher=0)], [kasten(1, faecher=31)],
    [kasten(kasten="X1"), kasten(2, kasten="X1")]])
def test_was_sich_widerspricht_wird_nicht_gespeichert(leer, kaesten_):
    with pytest.raises(SitzungsFehler):
        leer.sitzung.speichere_regal(entwurf(*kaesten_))
    assert leer.sende() == [] and leer.sitzung.ansicht()["regale"] == []


def test_ohne_die_faehigkeit_gibt_es_keinen_plan(welt):
    assert welt.sitzung.ansicht()["plan_moeglich"] is False
    welt.sitzung.zur_wahl()
    with pytest.raises(SitzungsFehler):
        welt.sitzung.speichere_regal(entwurf(kasten()))


# Kennungen


def test_nie_eine_kennung_die_je_vergeben_war(tmp_path):
    """Vergeben ist auch, was nur noch in einem entfernten Regal, an einem Buch oder hier wartend steht."""
    fern = plane(Server([exemplar(1, kasten="R5-A", boden="B7")]),
                 regal(1, regalkasten("R3-A"), regalkasten("R1-A", "B", 2)))
    fern.regal_ereignisse.append({
        **fern.regal_ereignisse[0], "kennung": kennung(4999), "zeitpunkt": "2026-12-02T10:00:00Z",
        "art": "regal_entfernt", "daten": {"regal": kennung(3001)}})
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    welt.fern.weg = True
    welt.sitzung.speichere_regal(entwurf(kasten()))
    welt.sitzung.speichere_regal(entwurf(kasten(), name="Regal 2"))
    welt.fern.weg = False
    assert [kaesten(d)[0][0] for d in angelegt(welt)] == ["R6-A", "R7-A"]


def test_ein_neuer_kasten_und_ein_neues_fach_bekommen_die_naechste_freie(tmp_path):
    fern = plane(Server([exemplar(1, kasten="R1-A", boden="B6")]),
                 regal(1, regalkasten("R1-A", faecher=("B1", "B2", "B3")), regalkasten("R1-B", "B", 2)))
    # Ein früheres Fach B4 und ein früherer Kasten C, beide inzwischen weg
    plane(fern, regal(1, regalkasten("R1-A", faecher=("B1", "B2", "B3", "B4")),
                      regalkasten("R1-B", "B", 2), regalkasten("R1-C", "C", 3)))
    plane(fern, regal(1, regalkasten("R1-A", faecher=("B1", "B2", "B3")), regalkasten("R1-B", "B", 2)))
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    welt.sitzung.speichere_regal(entwurf(
        {**kasten(kasten="R1-A", buchstabe="A"), "faecher": ["B1", "B2", "B3", None]},
        {**kasten(2, kasten="R1-B", buchstabe="B"), "faecher": ["B1", "B2"]},
        kasten(3, faecher=2), regal=kennung(3001)))
    (daten,) = angelegt(welt)
    assert daten["regal"] == kennung(3001)
    assert kaesten(daten) == [
        ("R1-A", "A", 1, 1, False, ["B1", "B2", "B3", "B7"]),
        ("R1-B", "B", 2, 1, False, ["B1", "B2"]),
        ("R1-D", "D", 3, 1, False, ["B1", "B2"])]


def test_ein_kasten_aus_den_fotos_behaelt_seine_boeden(tmp_path):
    fern = plane(Server([exemplar(n, boden=b) for n, b in enumerate(["B1", "B2", "B2", "B10"], 1)]))
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    (bekannt,) = welt.sitzung.ansicht()["bekannte_kaesten"]
    assert (bekannt["kasten"], bekannt["regal"], bekannt["faecher"]) == ("K01", None, ["B1", "B2", "B10"])
    welt.sitzung.speichere_regal(entwurf(kasten(kasten="K01", faecher=4)))
    assert kaesten(angelegt(welt)[0]) == [("K01", "A", 1, 1, False, ["B1", "B2", "B10", "B11"])]
    assert welt.sitzung.ansicht()["kaesten"] == []  # er steht jetzt im Regal


def test_vor_dem_umstellen_wird_gewarnt(tmp_path):
    fern = plane(Server(), regal(1, regalkasten("R1-A"), regalkasten("R1-B", "B", 2), name="Altes Regal"))
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    neu = entwurf(kasten(kasten="R1-B", faecher=2), name="Neues Regal", zimmer="Zimmer 2")
    with pytest.raises(Umstellen) as warnung:
        welt.sitzung.speichere_regal(neu)
    assert "R1-B" in str(warnung.value) and "Altes Regal" in str(warnung.value)
    assert welt.sende() == []
    welt.sitzung.speichere_regal(neu, umstellen=True)
    assert kaesten(angelegt(welt)[0]) == [("R1-B", "A", 1, 1, False, ["B1", "B2"])]
    stand = welt.sitzung.ansicht()["regale"]
    assert {r["name"]: [k["kasten"] for k in r["kaesten"]] for r in stand} == {
        "Altes Regal": ["R1-A"], "Neues Regal": ["R1-B"]}


def test_im_selben_regal_wird_nicht_gewarnt(tmp_path):
    fern = plane(Server(), regal(1, regalkasten("R1-A")))
    welt = Welt(tmp_path, fern)
    welt.sitzung.verbinde()
    welt.sitzung.speichere_regal(entwurf(
        {**kasten(kasten="R1-A", buchstabe="A"), "faecher": ["OBEN", "B1", "B2"]}, regal=kennung(3001)))
    assert len(angelegt(welt)) == 1


# Ablehnung


def test_ein_abgelehnter_plan_verlaesst_die_warteschlange_und_wird_gezeigt(leer):
    leer.sitzung.speichere_regal(entwurf(kasten()))
    leer.fern.ablehnen = "plan_widerspruechlich"
    leer.sende()
    stand = leer.sitzung.ansicht()
    assert stand["wartend"] == 0 and stand["regale"] == []
    (a,) = stand["abgelehnt"]
    assert (a["art"], a["name"], a["meldung"]) == ("regal_beschrieben", "Regal 1", "Abgelehnt.")
    assert leer.sitzung._versand.zu_senden() == []
