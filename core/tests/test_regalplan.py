"""Der Regalplan aus den Ereignissen (contracts/, „Regalplan“, Entscheidung 0018)."""
from datetime import UTC, datetime, timedelta
from itertools import permutations

import pytest

from kolophon_core.ereignisse import AppEreignis, Ereignisart
from kolophon_core.regalplan import REGAL_ARTEN, regalplan, stimmig, vergebene_kennungen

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


@pytest.mark.parametrize("kaesten", [
    [kasten("K1"), kasten("K1", "B", 2)],
    [kasten("K1"), kasten("K2", "A", 2)],
    [kasten("K1"), kasten("K2", "B", 1, 1)],
    [kasten(faecher=("B1", "B1"))],
    [kasten(faecher=("B1", "OBEN"))],
    [kasten(faecher=("OBEN", "OBEN"))],
], ids=["kennung", "buchstabe", "platz", "boden", "oben-unten", "oben-doppelt"])
def test_widerspruechliches(kaesten):
    assert not stimmig(regal("r1", *kaesten))


def test_kaesten_bleiben_in_der_beschriebenen_reihenfolge():
    assert kurz([ereignis(regal("r1", kasten("K2", "B", 2), kasten("K1")))]) == {"r1": ["K2", "K1"]}


def test_gibt_das_juengere_regal_den_kasten_frei_hat_ihn_wieder_das_aeltere():
    bisher = [ereignis(regal("r1", kasten("K1")), "a", 0), ereignis(regal("r2", kasten("K1")), "b", 1),
              ereignis(regal("r3", kasten("K1")), "c", 2)]
    assert kurz(bisher) == {"r1": [], "r2": [], "r3": ["K1"]}
    assert kurz([*bisher, entfernt("r3", minuten=3)]) == {"r1": [], "r2": ["K1"]}
    ohne = ereignis(regal("r3", kasten("K9")), "d", 3)
    assert kurz([*bisher, ohne]) == {"r1": [], "r2": ["K1"], "r3": ["K9"]}


def test_ohne_ereignisse_ist_nichts_vergeben():
    assert vergebene_kennungen([]) == {}


def test_vergeben_bleibt_auch_was_ueberholt_oder_entfernt_ist():
    ereignisse = [
        ereignis(regal("r1", kasten("K2", faecher=("OBEN", "B2", "B1")), kasten("K1", "B", 2)), "a", 0),
        # Ein Boden und ein Kasten fallen weg, ein Boden kommt dazu
        ereignis(regal("r1", kasten("K2", faecher=("B1", "B3"))), "b", 1),
        ereignis(regal("r2", kasten("K3", faecher=("B1",))), "c", 2),
        entfernt("r2", minuten=3),
    ]
    erwartet = {"K1": ("B1", "B2"), "K2": ("B1", "B2", "B3", "OBEN"), "K3": ("B1",)}
    for reihenfolge in permutations(ereignisse):
        vergeben = vergebene_kennungen(reihenfolge)
        assert vergeben == erwartet and list(vergeben) == ["K1", "K2", "K3"]
