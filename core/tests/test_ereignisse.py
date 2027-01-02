from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from kolophon_core.ereignisse import AppEreignis, Ereignisart, Rahmen, genannte_ausgaben, je_exemplar
from kolophon_core.korrekturen import aktueller_stand

T = datetime(2030, 1, 1, tzinfo=timezone.utc)
BILDER = {"bild-1": (Rahmen("e1", 0.0, 0.1, 0.2, 0.8), Rahmen("e2", 0.2, 0.1, 0.2, 0.8))}
AUSGABEN = {"x1": {"titel": "Nebelsee", "autoren": ["Erika Beispiel"], "erscheinungsjahr": 1999,
                   "isbn": None, "zustand": "neu", "widmung": "nein"}}


def verteile(ereignisse, bilder=BILDER):
    return je_exemplar(ereignisse, bilder, AUSGABEN)


def app(kennung, art, minuten=0, **daten):
    return AppEreignis(kennung, "geraet-1", T + timedelta(minutes=minuten), art, daten)


def stand(ereignisse, exemplar="e1"):
    zuordnung = verteile(ereignisse)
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
        ("entscheidung_besonders", dict(entscheidung="familie", notiz=None), "entscheidung", ("familie", None)),
        ("entscheidung_besonders", dict(entscheidung="doch_verkaufen", arten=["selten"]), "entscheidung",
         ("doch_verkaufen", ("selten",))),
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


def freigabe(*buecher):
    exemplare = [{"exemplar": e, "ausgabe": a} for e, a in buecher]
    return app("f", "freigegeben", 5, kasten="K01", boden=None, exemplare=exemplare)


def test_freigabe_gilt_fuer_die_genannten():
    ereignisse = [freigabe(("e1", None), ("e2", "x1"))]
    assert stand(ereignisse, "e1")["freigegeben"].wert is True
    assert stand(ereignisse, "e2")["freigegeben"].wert is True
    assert stand(ereignisse, "e3") == {}


def test_freigabe_ohne_ausgabe_heisst_nur_gesehen():
    assert set(stand([freigabe(("e1", None))])) == {"freigegeben"}


def test_welche_ausgaben_die_ereignisse_nennen():
    assert genannte_ausgaben([
        freigabe(("e1", None), ("e2", "x1")),
        app("a", "ausgabe_bestaetigt", exemplar="e1", ausgabe="x2"),
        app("b", "ausgabe_bestaetigt", exemplar="e1", ausgabe=None),  # fehlerhaft
        app("c", "angabe_korrigiert", exemplar="e1", feld="titel", wert="x3"),
    ]) == {"x1", "x2"}


def test_freigabe_mit_ausgabe_wirkt_wie_die_bestaetigung():
    angaben = stand([freigabe(("e1", "x1"))])
    assert (angaben["ausgabe"].wert, angaben["titel"].wert) == ("x1", "Nebelsee")


def test_ausgabe_bestaetigt_setzt_alle_angaben_zu_ihrem_zeitpunkt():
    def korrektur(kennung, minuten, feld, wert):
        return app(kennung, "angabe_korrigiert", minuten, exemplar="e1", feld=feld, wert=wert)

    angaben = stand([
        korrektur("a", 0, "titel", "vorher"),
        korrektur("b", 0, "zustand", "beschaedigt"),
        app("c", "ausgabe_bestaetigt", 1, exemplar="e1", ausgabe="x1"),
        korrektur("d", 2, "erscheinungsjahr", 2001),
    ])
    assert angaben["titel"].wert == "Nebelsee" and angaben["titel"].bestaetigt
    assert angaben["autoren"].wert == ("Erika Beispiel",)
    assert angaben["erscheinungsjahr"].wert == 2001
    # Leeres der Ausgabe setzt nichts; Zustand und Widmung gehören zum Exemplar
    assert "isbn" not in angaben and "widmung" not in angaben
    assert angaben["zustand"].wert == "beschaedigt"


def test_vorgemerkt_mit_bild_ohne_punkt_haelt_alle_buecher_zurueck():
    ereignisse = [vorgemerkt("a", bild="bild-1")]
    assert "vorgemerkt" in stand(ereignisse, "e1") and "vorgemerkt" in stand(ereignisse, "e2")


def test_vorgemerkt_mit_punkt_trifft_das_buch_an_der_stelle():
    ereignisse = [vorgemerkt("a", bild="bild-1", punkt={"x": 0.3, "y": 0.5})]
    assert stand(ereignisse, "e1") == {}
    assert "vorgemerkt" in stand(ereignisse, "e2")


def test_punkt_ohne_buch_haelt_das_ganze_bild_zurueck_und_bleibt_offen():
    ereignisse = [vorgemerkt("a", bild="bild-1", punkt={"x": 0.9, "y": 0.5})]
    assert "vorgemerkt" in stand(ereignisse, "e1") and "vorgemerkt" in stand(ereignisse, "e2")
    # Ein Nachbarfoto kann das Buch noch liefern
    assert [e.kennung for e in verteile(ereignisse).offen] == ["a"]
    nachbar = {"bild-1": BILDER["bild-1"] + (Rahmen("e3", 0.85, 0.1, 0.2, 0.8),)}
    zuordnung = verteile(ereignisse, nachbar)
    assert set(zuordnung.je_exemplar) == {"e3"} and zuordnung.offen == ()


@pytest.mark.parametrize("punkt", [{"x": "links", "y": 0.5}, {}, "oben"])
def test_unbrauchbarer_punkt_haelt_das_ganze_bild_zurueck(punkt):
    ereignisse = [vorgemerkt("a", bild="bild-1", punkt=punkt)]
    assert "vorgemerkt" in stand(ereignisse, "e1") and "vorgemerkt" in stand(ereignisse, "e2")


def test_unbrauchbares_exemplar_neben_dem_bild_wird_nicht_uebernommen():
    zuordnung = verteile([vorgemerkt("a", bild="bild-1", exemplar=5)])
    assert set(zuordnung.je_exemplar) == {"e1", "e2"}


def test_bei_liegenden_buechern_entscheidet_die_hoehe_des_punkts():
    stapel = {"bild-2": (Rahmen("e1", 0.0, 0.0, 0.5, 0.4), Rahmen("e2", 0.0, 0.5, 0.5, 0.4))}
    zuordnung = verteile([vorgemerkt("a", bild="bild-2", punkt={"x": 0.2, "y": 0.7})], stapel)
    assert set(zuordnung.je_exemplar) == {"e2"}


def test_unbekanntes_ziel_bleibt_offen():
    spaeter = vorgemerkt("a", bild="bild-9")
    nur_standort = app("b", "isbn_gescannt", isbn="9783000000010", standort={"kasten": "K01"})
    zuordnung = verteile([spaeter, nur_standort, spaeter])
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
    assert set(verteile([anders, erst]).je_exemplar) == {"e1"}


def test_arten_wie_im_vertrag():
    assert [a.value for a in Ereignisart] == [
        "ausgabe_bestaetigt", "angabe_korrigiert", "isbn_gescannt", "freigegeben", "vorgemerkt",
        "entscheidung_besonders", "status_geaendert", "standort_geaendert", "ankauf_gemeldet",
        "paket_zugeordnet", "regal_beschrieben", "regal_entfernt", "doch_zwei_buecher", "umstellung_geklaert",
    ]


@pytest.mark.parametrize(("art", "daten"), [
    ("doch_zwei_buecher", {"umstellung": "u1"}),
    ("umstellung_geklaert", {"frage": "f1", "gemeint": "e1"}),
    ("umstellung_geklaert", {"frage": "f1", "gemeint": None}),
])
def test_doch_zwei_und_die_antwort_betreffen_keine_angaben(art, daten):
    """Die Pipeline wertet sie selbst aus (contracts/, „Umgestellt oder doppelt“)."""
    zuordnung = verteile([app("a", art, **daten)])
    assert not zuordnung.abgelehnt and not zuordnung.je_exemplar and not zuordnung.offen


@pytest.mark.parametrize(("art", "daten"), [
    ("doch_zwei_buecher", {}),
    ("doch_zwei_buecher", {"umstellung": 1}),
    ("umstellung_geklaert", {"frage": "f1"}),
    ("umstellung_geklaert", {"gemeint": "e1"}),
    ("umstellung_geklaert", {"frage": "f1", "gemeint": ""}),
])
def test_unvollstaendig_ist_abgelehnt(art, daten):
    assert verteile([app("a", art, **daten)]).abgelehnt == ("a",)


@pytest.mark.parametrize("art", ["regal_beschrieben", "regal_entfernt"])
def test_der_regalplan_betrifft_kein_buch(art):
    """Weder offen noch abgelehnt: Er gilt als berücksichtigt und ändert nichts."""
    zuordnung = verteile([app("a", art, regal="r1", kaesten=[{"kasten": "K01"}])])
    assert not zuordnung.je_exemplar and not zuordnung.offen and not zuordnung.abgelehnt


def fehlerhaft(kennung, art="status_geaendert", zeitpunkt=T, **daten):
    return AppEreignis(kennung, "geraet-1", zeitpunkt, art, daten)


def test_fehlerhafte_ereignisse_werden_einzeln_abgelehnt():
    schlecht = [
        fehlerhaft("b", "gibt_es_nicht", exemplar="e1"),
        fehlerhaft("c", zeitpunkt=datetime(2030, 1, 1), exemplar="e1", status="offen"),
        fehlerhaft("d", zeitpunkt="2030-01-01T00:00:00Z", exemplar="e1", status="offen"),
        fehlerhaft("e", exemplar="e1"),
        fehlerhaft("f", exemplar=["e1"], status="offen"),
        fehlerhaft("g", "angabe_korrigiert", exemplar="e1", feld="entscheidung", wert="doch_verkaufen"),
        fehlerhaft("h", "angabe_korrigiert", exemplar="e1", feld="status", wert="offen"),
        fehlerhaft("i", "angabe_korrigiert", exemplar="e1", feld="erscheinungsjahr", wert="alt"),
        fehlerhaft("j", "angabe_korrigiert", exemplar="e1", feld="autoren", wert="A"),
        fehlerhaft("k", "ankauf_gemeldet", exemplar="e1", angenommen="ja"),
        fehlerhaft("l", "paket_zugeordnet", exemplar="e1"),
        fehlerhaft("m", "freigegeben", exemplare=["e1"]),
        fehlerhaft("n", "vorgemerkt", grund="ohne Ziel"),
        AppEreignis("o", "geraet-1", T, "status_geaendert", None),
        fehlerhaft("p", "entscheidung_besonders", exemplar="e1", entscheidung="doch_verkaufen"),
        fehlerhaft("q", "entscheidung_besonders", exemplar="e1", entscheidung="doch_verkaufen",
                   arten="selten"),
    ]
    gut = app("a", "status_geaendert", exemplar="e1", status="spenden")
    zuordnung = verteile(schlecht + [gut])
    assert zuordnung.abgelehnt == tuple("bcdefghijklmnopq")
    assert [a.kennung for a in zuordnung.je_exemplar["e1"]] == ["a"]
    assert zuordnung.offen == ()


def test_freigabe_ohne_exemplare_ist_erledigt():
    zuordnung = verteile([app("a", "freigegeben", kasten="K01", boden=None, exemplare=[])])
    assert zuordnung.je_exemplar == {} and zuordnung.offen == ()


@pytest.mark.parametrize(
    "mangel",
    [dict(geraet=""), dict(kennung=""), dict(zeitpunkt=datetime(2030, 1, 1)),
     dict(zeitpunkt="gestern"), dict(empfangen=datetime(2030, 1, 1))],
)
def test_eine_abgelehnte_vormerkung_mit_ziel_sperrt_trotzdem(mangel):
    gut = vorgemerkt("v", exemplar="e1")
    zuordnung = verteile([replace(gut, **mangel)])
    assert len(zuordnung.abgelehnt) == 1
    assert [e.feld for e in zuordnung.je_exemplar["e1"]] == ["vorgemerkt"]
    bild = verteile([replace(vorgemerkt("w", bild="bild-1"), **mangel)])
    assert set(bild.je_exemplar) == {"e1", "e2"}


def test_mehrere_vormerkungen_ohne_kennung_gehen_nicht_verloren():
    alle = [replace(vorgemerkt("", exemplar=x), kennung="") for x in ("e1", "e2")]
    assert set(verteile(alle).je_exemplar) == {"e1", "e2"}


def test_empfangen_geht_in_die_angabe_mit():
    ereignis = replace(app("a", "status_geaendert", exemplar="e1", status="spenden"), empfangen=T)
    assert verteile([ereignis]).je_exemplar["e1"][0].empfangen == T
