"""Der Regalplan aus den Ereignissen (contracts/, „Regalplan“, Entscheidung 0018)."""
from datetime import UTC, datetime, timedelta
from itertools import permutations

import pytest

from kolophon_core.ereignisse import AppEreignis, Ereignisart
from kolophon_core.regalplan import REGAL_ARTEN, ablehnungsgrund, kasten_vergeben, regalplan, stimmig

START = datetime(2030, 1, 1, tzinfo=UTC)


def kasten(code="R1-A", buchstabe="A", spalte=1, ebene=1, faecher=("B1", "B2"), **mehr):
    return {"kasten": code, "buchstabe": buchstabe, "spalte": spalte, "ebene": ebene,
            "aufsatz": False, "faecher": [{"boden": b} for b in faecher]} | mehr


def regal(kennung="r1", *kaesten, **mehr):
    return {"regal": kennung, "wohnung": "Nordwohnung", "zimmer": "Lesezimmer",
            "name": "Fensterregal", "kaesten": list(kaesten or [kasten()])} | mehr


def ereignis(daten, kennung="e1", minuten=0, art=Ereignisart.REGAL_BESCHRIEBEN):
    return AppEreignis(kennung, "geraet", START + timedelta(minutes=minuten), art, daten)


def entfernt(regalkennung="r1", kennung="e9", minuten=0):
    return ereignis({"regal": regalkennung}, kennung, minuten, Ereignisart.REGAL_ENTFERNT)


def kurz(ereignisse):
    return {r.daten["regal"]: [k["kasten"] for k in r.kaesten] for r in regalplan(ereignisse)}


def test_die_arten_des_regalplans():
    assert set(REGAL_ARTEN) == {"regal_beschrieben", "regal_entfernt"}


def test_ohne_ereignisse_ist_der_plan_leer():
    assert regalplan([]) == []


def test_andere_ereignisse_zaehlen_nicht():
    anderes = AppEreignis("x", "geraet", START, "status_geaendert", {"exemplar": "a", "status": "offen"})
    assert regalplan([anderes]) == []


def test_je_regal_gilt_das_juengste_auch_wenn_es_zuerst_kommt():
    alt = ereignis(regal("r1", kasten("K1")), "a", 0)
    neu = ereignis(regal("r1", kasten("K2"), zimmer="Arbeitszimmer"), "b", 5)
    for reihenfolge in permutations([alt, neu]):
        (r,) = regalplan(reihenfolge)
        assert r.daten["zimmer"] == "Arbeitszimmer" and r.ereignis.kennung == "b"
        assert [k["kasten"] for k in r.kaesten] == ["K2"]


def test_bei_gleichstand_gilt_die_groessere_kennung():
    a = ereignis(regal("r1", name="A"), "a")
    b = ereignis(regal("r1", name="B"), "b")
    for reihenfolge in permutations([a, b]):
        assert [r.daten["name"] for r in regalplan(reihenfolge)] == ["B"]


def test_entfernt_und_spaeter_wieder_beschrieben():
    erst = ereignis(regal(), "a", 0)
    weg = entfernt(minuten=1)
    assert regalplan([erst, weg]) == []
    # Ein älteres Entfernen ändert nichts
    assert kurz([ereignis(regal(), "a", 2), weg]) == {"r1": ["R1-A"]}
    assert kurz([erst, weg, ereignis(regal(), "c", 3)]) == {"r1": ["R1-A"]}


def test_ein_kasten_steht_nur_im_juengeren_regal():
    alt = ereignis(regal("r1", kasten("K1"), kasten("K2", "B", 2)), "a", 0)
    neu = ereignis(regal("r2", kasten("K2")), "b", 1)
    for reihenfolge in permutations([alt, neu]):
        assert kurz(reihenfolge) == {"r1": ["K1"], "r2": ["K2"]}


def test_sortiert_nach_wohnung_zimmer_und_name():
    ereignisse = [
        ereignis(regal("r1", kasten("K1"), zimmer="b"), "a"),
        ereignis(regal("r2", kasten("K2"), zimmer="a", name="z"), "b"),
        ereignis(regal("r3", kasten("K3"), zimmer="a", name="a"), "c"),
    ]
    assert [r.daten["regal"] for r in regalplan(ereignisse)] == ["r3", "r2", "r1"]


def test_ein_stimmiger_plan():
    assert stimmig(regal("r1", kasten("K1", faecher=("OBEN", "B1", "B3", "B2")),
                         kasten("K2", "B", 2, faecher=("B1",)), kasten("K3", "C", 2, 2)))


UMRISS = {"foto": "a" * 64, "x": 0.7, "y": 0.1, "breite": 0.3, "hoehe": 0.9}


@pytest.mark.parametrize("kaesten", [
    [kasten("K1"), kasten("K1", "B", 2)],
    [kasten("K1"), kasten("K2", "A", 2)],
    [kasten("K1"), kasten("K2", "B", 1, 1)],
    [kasten(faecher=("B1", "B1"))],
    [kasten(faecher=("B1", "OBEN"))],
    [kasten(faecher=("OBEN", "OBEN"))],
    [kasten(umriss=UMRISS | {"breite": 0.4})],
    [kasten(umriss=UMRISS | {"y": 0.2})],
    [kasten() | {"faecher": [{"boden": "B1", "umriss": UMRISS | {"x": 0.8}}]}],
], ids=["kennung", "buchstabe", "platz", "boden", "oben-unten", "oben-doppelt", "breite", "hoehe",
        "fach"])
def test_widerspruechliches(kaesten):
    assert not stimmig(regal("r1", *kaesten))


def test_ein_umriss_bis_an_den_rand_ist_stimmig():
    # 0.7 + 0.3 und 0.1 + 0.9 sind als Gleitkommazahlen nicht genau 1
    assert stimmig(regal("r1", kasten(umriss=UMRISS)))
    assert stimmig(regal("r1", kasten(umriss=None)))


def test_kasten_eines_anderen_regals_ist_vergeben():
    bisher = [ereignis(regal("r1", kasten("K1")), "a", 0)]
    assert kasten_vergeben(ereignis(regal("r2", kasten("K1")), "b", 1), bisher)
    assert not kasten_vergeben(ereignis(regal("r2", kasten("K2")), "b", 1), bisher)
    # Auch eine ältere Beschreibung eines anderen Regals nähme ihn nicht weg
    assert kasten_vergeben(ereignis(regal("r2", kasten("K1")), "b", -1), bisher)


def test_das_eigene_regal_darf_seine_kaesten_wieder_nennen():
    bisher = [ereignis(regal("r1", kasten("K1")), "a", 0)]
    assert not kasten_vergeben(ereignis(regal("r1", kasten("K1")), "b", 1), bisher)


def test_nach_dem_entfernen_oder_umstellen_ist_der_kasten_frei():
    erst = ereignis(regal("r1", kasten("K1")), "a", 0)
    neu = ereignis(regal("r2", kasten("K1")), "c", 2)
    assert not kasten_vergeben(neu, [erst, entfernt(minuten=1)])
    assert not kasten_vergeben(neu, [erst, ereignis(regal("r1", kasten("K2")), "b", 1)])


def test_eine_ueberholte_beschreibung_nimmt_niemandem_etwas_weg():
    bisher = [ereignis(regal("r1", kasten("K1")), "a", 0),
              ereignis(regal("r2", kasten("K2")), "b", 5)]
    assert not kasten_vergeben(ereignis(regal("r2", kasten("K1")), "c", 1), bisher)


def test_entfernen_vergibt_nichts():
    assert not kasten_vergeben(entfernt(minuten=1), [ereignis(regal(), "a", 0)])


def test_grund_der_ablehnung():
    bisher = [ereignis(regal("r1", kasten("K1")), "a", 0)]
    assert ablehnungsgrund(ereignis(regal("r2", kasten("K2")), "b", 1), bisher) is None
    assert ablehnungsgrund(ereignis(regal("r2", kasten("K1")), "b", 1), bisher) == "kasten_vergeben"
    widerspruch = regal("r2", kasten("K2"), kasten("K3"))
    assert ablehnungsgrund(ereignis(widerspruch, "b", 1), bisher) == "plan_widerspruechlich"
    assert ablehnungsgrund(entfernt(minuten=1), bisher) is None
