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


def plan(api):
    antwort = api.get("/v1/shelves")
    assert antwort.status_code == 200, antwort.text
    vertrag.pruefe("api/Regale", antwort.json())
    return antwort.json()["regale"]


def kurz(api):
    return {r["regal"]: [k["kasten"] for k in r["kaesten"]] for r in plan(api)}


def test_ohne_plan_ist_die_liste_leer(api):
    assert plan(api) == []


def test_sofort_sichtbar_wie_gesendet(api):
    umriss = {"foto": "a" * 64, "x": 0.1, "y": 0.2, "breite": 0.5, "hoehe": 0.7}
    ereignis = daten.regal_beschrieben(R1, kasten() | {"umriss": umriss})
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


def test_kasten_nur_in_einem_regal(api):
    erstes = daten.regal_beschrieben(R1, kasten("K1"))
    zweites = daten.regal_beschrieben(R2, kasten("K1"), zeitpunkt=SPAETER)
    assert sende(api, erstes) == [("angenommen", None)]
    [ergebnis] = api.post("/v1/events", json={"ereignisse": [zweites]}).json()["ergebnisse"]
    assert (ergebnis["grund"], ergebnis["meldung"]) == (
        "kasten_vergeben", "Ein Kasten gehört schon zu einem anderen Regal.")
    assert kurz(api) == {R1: ["K1"]}


def test_umstellen_in_einem_stapel(api):
    assert sende(api, daten.regal_beschrieben(R1, kasten("K1"), kasten("K2", "B", 2))) == [("angenommen", None)]
    assert sende(api, daten.regal_beschrieben(R1, kasten("K2", "B", 2), zeitpunkt=SPAETER),
                 daten.regal_beschrieben(R2, kasten("K1"), zeitpunkt=SPAETER)) == [("angenommen", None)] * 2
    assert kurz(api) == {R1: ["K2"], R2: ["K1"]}


def test_wiederholung_bleibt_bekannt(welt, api):
    """Auch wenn der Kasten inzwischen anderswo steht: Angenommen ist angenommen."""
    erstes = daten.regal_beschrieben(R1, kasten("K1"))
    assert sende(api, erstes) == [("angenommen", None)]
    assert sende(api, entfernt(), daten.regal_beschrieben(R2, kasten("K1"), zeitpunkt=SPAETER)) == [
        ("angenommen", None)] * 2
    assert sende(api, erstes) == [("bekannt", None)]
    assert kurz(api) == {R2: ["K1"]}


def test_die_datei_traegt_das_ereignis(welt, api):
    ereignis = beschrieben()
    sende(api, ereignis)
    [datei] = (welt.ordner() / "ereignisse").iterdir()
    inhalt = json.loads(datei.read_text())
    vertrag.pruefe("ablage/ereignis", inhalt)
    assert inhalt["ereignis"] == ereignis and welt.pipeline.laeufe == ["probe-a"]
