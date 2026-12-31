from datetime import datetime, timedelta, timezone

import pytest

from kolophon_core.ereignisse import AppEreignis, Ereignisart, Rahmen, je_exemplar
from kolophon_core.korrekturen import aktueller_stand

T = datetime(2030, 1, 1, tzinfo=timezone.utc)
BILDER = {"bild-1": (Rahmen("e1", 0.0, 0.1, 0.2, 0.8), Rahmen("e2", 0.2, 0.1, 0.2, 0.8))}


def app(kennung, art, minuten=0, **daten):
    return AppEreignis(kennung, "geraet-1", T + timedelta(minutes=minuten), art, daten)


def stand(ereignisse, exemplar="e1"):
    zuordnung = je_exemplar(ereignisse, BILDER)
    return aktueller_stand([], zuordnung.je_exemplar.get(exemplar, ()))


def vorgemerkt(kennung, **ziel):
    return app(kennung, "vorgemerkt", art_des_werts=None, grund="Zettel", **ziel)


@pytest.mark.parametrize(
    "art, daten, feld, wert",
    [
        ("angabe_korrigiert", dict(feld="titel", wert="Nebelsee"), "titel", "Nebelsee"),
        ("angabe_korrigiert", dict(feld="autoren", wert=["A", "B"]), "autoren", ("A", "B")),
        ("angabe_korrigiert", dict(feld="titel", wert=None), "titel", None),
        ("ausgabe_bestaetigt", dict(ausgabe="x1"), "ausgabe", "x1"),
        ("isbn_gescannt", dict(isbn="9783000000010"), "isbn_gescannt", "9783000000010"),
        ("entscheidung_besonders", dict(entscheidung="familie", notiz=None), "entscheidung", "familie"),
        ("status_geaendert", dict(status="entnommen"), "status", "entnommen"),
        ("standort_geaendert", dict(standort={"kasten": "K01", "boden": "B1"}), "standort",
         (("boden", "B1"), ("kasten", "K01"))),
        ("ankauf_gemeldet", dict(angenommen=False), "angenommen", False),
        ("paket_zugeordnet", dict(paket="P1"), "paket", "P1"),
    ],
)
def test_ereignis_wird_zur_angabe(art, daten, feld, wert):
    angaben = stand([app("a", art, exemplar="e1", **daten)])
    assert angaben[feld].wert == wert and angaben[feld].bestaetigt


def test_freigabe_gilt_fuer_die_genannten():
    ereignisse = [app("a", "freigegeben", kasten="K01", boden=None, exemplare=["e1", "e2"])]
    assert stand(ereignisse, "e1")["freigegeben"].wert is True
    assert stand(ereignisse, "e2")["freigegeben"].wert is True
    assert stand(ereignisse, "e3") == {}


def test_vorgemerkt_mit_bild_ohne_punkt_haelt_alle_buecher_zurueck():
    ereignisse = [vorgemerkt("a", bild="bild-1")]
    assert "vorgemerkt" in stand(ereignisse, "e1") and "vorgemerkt" in stand(ereignisse, "e2")


def test_vorgemerkt_mit_punkt_trifft_das_buch_an_der_stelle():
    ereignisse = [vorgemerkt("a", bild="bild-1", punkt={"x": 0.3, "y": 0.5})]
    assert stand(ereignisse, "e1") == {}
    assert "vorgemerkt" in stand(ereignisse, "e2")


def test_punkt_ohne_buch_haelt_das_ganze_bild_zurueck():
    ereignisse = [vorgemerkt("a", bild="bild-1", punkt={"x": 0.9, "y": 0.5})]
    assert "vorgemerkt" in stand(ereignisse, "e1") and "vorgemerkt" in stand(ereignisse, "e2")


def test_unbekanntes_ziel_bleibt_offen():
    spaeter = vorgemerkt("a", bild="bild-9")
    nur_standort = app("b", "isbn_gescannt", isbn="9783000000010", standort={"kasten": "K01"})
    zuordnung = je_exemplar([spaeter, nur_standort, spaeter], BILDER)
    assert zuordnung.je_exemplar == {}
    assert [e.kennung for e in zuordnung.offen] == ["a", "b"]


def test_gleiche_zeit_die_groessere_kennung_gewinnt():
    erst = app("a", "status_geaendert", exemplar="e1", status="spenden")
    dann = app("b", "status_geaendert", exemplar="e1", status="verkaufen")
    for reihenfolge in ([erst, dann], [dann, erst]):
        assert stand(reihenfolge)["status"].wert == "verkaufen"


def test_doppelte_kennung_mit_anderem_ziel_zaehlt_einmal():
    erst = app("a", "status_geaendert", 0, exemplar="e1", status="spenden")
    anders = app("a", "status_geaendert", 1, exemplar="e2", status="spenden")
    assert set(je_exemplar([anders, erst], BILDER).je_exemplar) == {"e1"}


def test_arten_wie_im_vertrag():
    assert [a.value for a in Ereignisart] == [
        "ausgabe_bestaetigt", "angabe_korrigiert", "isbn_gescannt", "freigegeben", "vorgemerkt",
        "entscheidung_besonders", "status_geaendert", "standort_geaendert", "ankauf_gemeldet",
        "paket_zugeordnet",
    ]
    with pytest.raises(ValueError):
        app("a", "gibt_es_nicht")


def test_freigabe_ohne_exemplare_ist_erledigt():
    zuordnung = je_exemplar([app("a", "freigegeben", kasten="K01", boden=None, exemplare=[])], BILDER)
    assert zuordnung.je_exemplar == {} and zuordnung.offen == ()
