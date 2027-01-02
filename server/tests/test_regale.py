"""Der Regalplan: sofort sichtbar, ohne Bücher und ohne Pipeline (contracts/, „Regalplan“)."""
import json
from functools import partial

import kolophon_contracts as vertrag
import pytest

import daten
from conftest import sende

R1, R2 = daten.kennung("regal1"), daten.kennung("regal2")
SPAETER = "2030-01-01T11:00:00Z"


kasten = daten.regal_kasten
beschrieben = partial(daten.regal_beschrieben, regal=R1)


def entfernt(regal=R1, zeitpunkt=SPAETER):
    return daten.ereignis("regal_entfernt", zeitpunkt=zeitpunkt, regal=regal)


def antwort_von(api):
    antwort = api.get("/v1/shelves")
    assert antwort.status_code == 200, antwort.text
    vertrag.pruefe("api/Regale", antwort.json())
    return antwort.json()


def plan(api):
    return antwort_von(api)["regale"]


def vergeben(api):
    return {v["kasten"]: v["boeden"] for v in antwort_von(api)["vergeben"]}


def kurz(api):
    return {r["regal"]: [k["kasten"] for k in r["kaesten"]] for r in plan(api)}


def test_ohne_plan_ist_die_liste_leer(api):
    assert antwort_von(api) == {"regale": [], "vergeben": []}


def test_sofort_sichtbar_wie_gesendet(api):
    # Absichtlich nicht alphabetisch: Die Reihenfolge der Beschreibung bleibt
    ereignis = daten.regal_beschrieben(R1, kasten("K2", "B", 2), kasten("K1", boeden=("B2", "B1")))
    assert sende(api, ereignis) == [("angenommen", None)]
    assert plan(api) == [ereignis["daten"] | {"zeitpunkt": daten.ZEIT}]


def test_ohne_stand_der_pipeline_und_ohne_tabellen(welt, monkeypatch):
    """Die Sammlung ist leer und nie verarbeitet worden."""
    api = welt.api()
    assert sende(api, beschrieben()) == [("angenommen", None)]
    (welt.ordner() / "stand.json").unlink()

    def weg(*a, **k):
        raise ConnectionError("Spark ist weg")

    monkeypatch.setattr(welt.tabellen, "lies", weg)
    assert kurz(api) == {R1: ["R1-A"]}


def test_in_jeder_sammlung_und_nur_in_der_eigenen(welt):
    bibliothek = welt.api("regal")
    assert sende(bibliothek, beschrieben(sammlung="regal")) == [("angenommen", None)]
    assert len(plan(bibliothek)) == 1 and plan(welt.api()) == []


def test_info_nennt_die_faehigkeit(welt):
    for sammlung in ("probe-a", "regal"):
        assert "shelves" in welt.api(sammlung).get("/v1/info").json()["faehigkeiten"]


def test_juengstes_gilt_und_entfernen(api):
    neu = beschrieben(zeitpunkt=SPAETER, zimmer="Arbeitszimmer")
    assert sende(api, neu, beschrieben()) == [("angenommen", None)] * 2
    assert [r["zimmer"] for r in plan(api)] == ["Arbeitszimmer"]
    assert sende(api, entfernt(zeitpunkt="2030-01-01T11:30:00Z")) == [("angenommen", None)]
    assert plan(api) == []


def test_entfernen_eines_unbekannten_regals_ist_kein_fehler(api):
    assert sende(api, entfernt()) == [("angenommen", None)]
    assert plan(api) == []


@pytest.mark.parametrize("kaesten", [
    [kasten("K1"), kasten("K1", "B", 2)],
    [kasten("K1"), kasten("K2", "A", 2)],
    [kasten(boeden=("B1", "B1"))],
], ids=["kennung", "buchstabe", "boden"])
def test_widerspruechlicher_plan_wird_abgelehnt(welt, api, kaesten):
    ereignis = daten.regal_beschrieben(R1, *kaesten)
    antwort = api.post("/v1/events", json={"ereignisse": [ereignis]})
    [ergebnis] = antwort.json()["ergebnisse"]
    assert (ergebnis["ergebnis"], ergebnis["grund"]) == ("abgelehnt", "plan_widerspruechlich")
    assert ergebnis["meldung"] == "Der Regalplan widerspricht sich."
    assert plan(api) == [] and not list((welt.ordner() / "ereignisse").iterdir())
    assert welt.pipeline.laeufe == []


def zwei_regale():
    """Beide nennen K1, das zweite ist jünger."""
    return (daten.regal_beschrieben(R1, kasten("K1")),
            daten.regal_beschrieben(R2, kasten("K1"), zeitpunkt=SPAETER))


@pytest.mark.parametrize("umgekehrt", [False, True], ids=["aelteres-zuerst", "juengeres-zuerst"])
@pytest.mark.parametrize("stapel", [True, False], ids=["ein-stapel", "nacheinander"])
def test_ein_kasten_in_zwei_regalen_steht_im_juengeren(api, umgekehrt, stapel):
    ereignisse = zwei_regale()[::-1] if umgekehrt else zwei_regale()
    if stapel:
        assert sende(api, *ereignisse) == [("angenommen", None)] * 2
    else:
        for ereignis in ereignisse:
            assert sende(api, ereignis) == [("angenommen", None)]
    assert kurz(api) == {R1: [], R2: ["K1"]}


def test_umstellen_braucht_nur_ein_ereignis(api):
    assert sende(api, daten.regal_beschrieben(R1, kasten("K1"), kasten("K2", "B", 2))) == [
        ("angenommen", None)]
    assert sende(api, daten.regal_beschrieben(R2, kasten("K1"), zeitpunkt=SPAETER)) == [
        ("angenommen", None)]
    assert kurz(api) == {R1: ["K2"], R2: ["K1"]}
    # Gibt das jüngere Regal den Kasten frei, hat ihn wieder das ältere
    assert sende(api, entfernt(R2, "2030-01-01T11:30:00Z")) == [("angenommen", None)]
    assert kurz(api) == {R1: ["K1", "K2"]}


def test_zwei_sammlungen_teilen_sich_keine_kennung(welt):
    a, b = welt.api("probe-a"), welt.api("regal")
    assert sende(a, daten.regal_beschrieben(R1, kasten("K1", boeden=("B1",)))) == [("angenommen", None)]
    assert sende(b, daten.regal_beschrieben(
        R2, kasten("K1", boeden=("B2",)), sammlung="regal", zeitpunkt=SPAETER)) == [("angenommen", None)]
    assert kurz(a) == {R1: ["K1"]} and kurz(b) == {R2: ["K1"]}
    assert vergeben(a) == {"K1": ["B1"]} and vergeben(b) == {"K1": ["B2"]}


def test_vergeben_bleibt_nach_ueberholen_und_entfernen(api):
    assert sende(api, daten.regal_beschrieben(
        R1, kasten("K2", boeden=("OBEN", "B2", "B1")), kasten("K1", "B", 2, boeden=("B1",)))) == [
        ("angenommen", None)]
    # Ein Kasten und ein Boden fallen weg
    assert sende(api, daten.regal_beschrieben(
        R1, kasten("K2", boeden=("B1",)), zeitpunkt=SPAETER)) == [("angenommen", None)]
    erwartet = {"K1": ["B1"], "K2": ["B1", "B2", "OBEN"]}
    assert vergeben(api) == erwartet and list(vergeben(api)) == ["K1", "K2"]
    assert sende(api, entfernt(R1, "2030-01-01T11:30:00Z")) == [("angenommen", None)]
    assert plan(api) == [] and vergeben(api) == erwartet


def test_wiederholung_bleibt_bekannt(api):
    erstes = daten.regal_beschrieben(R1, kasten("K1"))
    assert sende(api, erstes) == [("angenommen", None)]
    assert sende(api, erstes) == [("bekannt", None)]
    assert kurz(api) == {R1: ["K1"]}


def test_die_datei_traegt_das_ereignis(welt, api):
    ereignis = beschrieben()
    sende(api, ereignis)
    [datei] = (welt.ordner() / "ereignisse").iterdir()
    inhalt = json.loads(datei.read_text())
    vertrag.pruefe("ablage/ereignis", inhalt)
    assert inhalt["ereignis"] == ereignis and welt.pipeline.laeufe == ["probe-a"]
