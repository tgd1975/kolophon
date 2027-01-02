"""Ein Scan am Regal legt ein vorgemerktes Buch ein zweites Mal an (contracts/, „Zweites Exemplar“)."""
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from kolophon_core.besondere import Art, Grund
from kolophon_core.buch import Buch
from kolophon_core.sperre import Sperrangaben, gesperrt
from kolophon_core.status import Status
from kolophon_core.vormerkung import Entscheidung, Entscheidungsart
from kolophon_core.zweitexemplar import (
    Regalbuch, wartende_zweitexemplare, zweitexemplar_gruende,
)

T = datetime(2030, 1, 1, tzinfo=UTC)
ISBN = "9783000000010"
VORGEMERKT = Grund(Art.PERSOENLICH, T, "hand", "ereignis-1")


def _buch(kennung, *, titel="Der Prozess", autoren=("Franz Kafka",), isbn=ISBN, gruende=(),
          entscheidung=None, kasten="K01", boden="B2", minuten=0, sprache="de", band=None,
          offen=False, hindernis=False, reihe=None):
    return Regalbuch(
        Buch(kennung, titel=titel, autoren=autoren, sprache=sprache, reihe=reihe, band=band),
        frozenset({isbn} if isbn else ()),
        Sperrangaben(Status.OFFEN, tuple(gruende), entscheidung=entscheidung,
                     geprueft=not (offen or hindernis)),
        kasten, boden, T + timedelta(minutes=minuten), pruefung_offen=offen)


def _bestand(buecher, vom_scan) -> dict:
    """`vom_scan`: die mit eigener gescannter ISBN oder vom Scan am Regal angelegten."""
    return {b.buch.exemplar: replace(b, vom_scan=b.buch.exemplar in vom_scan) for b in buecher}


def _gruende(*buecher, vom_scan=("neu",)) -> dict:
    return zweitexemplar_gruende(_bestand(buecher, vom_scan))


def _neu(**anders):
    return _buch("neu", **({"kasten": "K09", "boden": None, "minuten": 5} | anders))


def test_gleiche_isbn_wie_ein_vorgemerktes_buch():
    (grund,) = _gruende(_buch("alt", gruende=[VORGEMERKT]), _neu())["neu"]
    assert (grund.quelle, grund.art, grund.ausloeser) == (
        "regel", Art.PERSOENLICH, "persoenlich/zweitexemplar/alt")
    assert "Kasten K01, Boden B2" in grund.grund and "Der Prozess" in grund.grund
    assert ISBN in grund.beleg and grund.sicherheit == 1.0
    assert grund.zeitpunkt == T + timedelta(minutes=5)


def test_ohne_boden_nennt_der_text_nur_den_kasten():
    (grund,) = _gruende(_buch("alt", gruende=[VORGEMERKT], boden=None), _neu())["neu"]
    assert "Kasten K01" in grund.grund and "Boden" not in grund.grund


def test_das_zweite_exemplar_ist_gesperrt():
    neu = _neu()
    gruende = _gruende(_buch("alt", gruende=[VORGEMERKT]), neu)["neu"]
    assert gesperrt(Sperrangaben(Status.OFFEN, gruende, geprueft=True))


@pytest.mark.parametrize("art", [
    Entscheidungsart.BEHALTEN, Entscheidungsart.FAMILIE, Entscheidungsart.ARCHIV_BIBLIOTHEK,
    Entscheidungsart.ANTIQUARIAT])
def test_auch_entschieden_bleibt_es_ein_gegenstueck(art):
    mit_grund = _buch("alt", gruende=[VORGEMERKT], entscheidung=Entscheidung(art, T))
    assert [g.art for g in _gruende(mit_grund, _neu())["neu"]] == [Art.PERSOENLICH]
    ohne_grund = _buch("alt", entscheidung=Entscheidung(art, T))
    assert [g.art for g in _gruende(ohne_grund, _neu())["neu"]] == [Art.UNBESTIMMT]


def test_je_art_eine_zeile():
    gruende = [VORGEMERKT, Grund(Art.HISTORISCH, T, "regel", "historisch/alter"),
               Grund(Art.HISTORISCH, T, "ki", "a/0")]
    ergebnis = _gruende(_buch("alt", gruende=gruende), _neu())["neu"]
    assert sorted(g.art for g in ergebnis) == [Art.HISTORISCH, Art.PERSOENLICH]


def test_freigegebenes_und_freies_buch_sind_kein_gegenstueck():
    frei = _buch("frei")
    freigegeben = _buch("alt", gruende=[VORGEMERKT], entscheidung=Entscheidung(
        Entscheidungsart.DOCH_VERKAUFEN, T + timedelta(hours=1), frozenset({Art.PERSOENLICH})))
    assert not _gruende(frei, freigegeben, _neu())


def test_gleiche_isbn_gilt_auch_ohne_scan():
    alt, doppel = _buch("alt", gruende=[VORGEMERKT]), _buch("neu")
    assert [g.beleg for g in _gruende(alt, doppel, vom_scan=())["neu"]] == [f"Gleiche ISBN: {ISBN}"]
    assert not _gruende(alt, vom_scan=("alt",))  # nicht an sich selbst


def test_titel_und_autor_gelten_nur_mit_eigenem_scan():
    alt = _buch("alt", gruende=[VORGEMERKT], isbn=None)
    assert not _gruende(alt, _buch("neu"), vom_scan=())  # sonst sperrte ein Band die ganze Ausgabe
    assert _gruende(alt, _buch("neu"), vom_scan=("neu",))


@pytest.mark.parametrize("alt, neu", [
    ({}, {}),
    ({"titel": "Prozess", "sprache": None}, {}),
    ({"autoren": ("Kafka, Franz",)}, {}),
    ({"autoren": ()}, {}),  # unbekannt widerspricht nicht
    ({}, {"autoren": ()}),
    ({"autoren": ("Max Brod", "Franz Kafka")}, {}),
    ({"autoren": ("Kafka",)}, {}),
    ({"autoren": ("F. Kafka",)}, {}),
    ({"autoren": ("Franz Kafka",)}, {"autoren": ("Kafka, Franz",)}),
    ({"autoren": ("Valdecasas",)}, {"autoren": ("M. Valdecasas",)}),
    ({"autoren": ("Thomas Mann",)}, {"autoren": ("Mann, Paul Thomas",)}),
    ({"autoren": ("F. K.",)}, {}),  # ohne ein ganzes Wort lässt sich nicht widersprechen
    ({}, {"titel": "Der Prozess : Roman"}),
    ({"titel": "Der Prozess: Roman"}, {}),
    ({"band": "I"}, {"band": "1"}),
    ({"sprache": None}, {"titel": "Prozess"}),
    ({"titel": "Prozess"}, {"sprache": None}),
    ({"reihe": "Reclam", "band": "01"}, {"reihe": "reclam", "band": "1"}),
    ({"reihe": "Reclam", "band": "1"}, {"reihe": "Fischer", "band": "2"}),  # Nummern zweier Reihen
    ({"reihe": "Reclam", "band": "1"}, {"band": "2"}),
    ({"band": "1"}, {"band": "2"}),
    ({"titel": "Мастер и Маргарита", "autoren": ("Булгаков",), "sprache": "ru"},
     {"titel": "Master i Margarita", "autoren": ("Bulgakov",), "sprache": "ru"}),
    ({"band": "1"}, {}),
])
def test_ohne_gleiche_isbn_zaehlen_titel_und_autor(alt, neu):
    ergebnis = _gruende(_buch("alt", gruende=[VORGEMERKT], isbn=None, **alt), _neu(**neu))
    assert [g.beleg for g in ergebnis["neu"]] == ["Gleicher Titel und Autor"]


@pytest.mark.parametrize("alt, neu", [
    ({"autoren": ("Max Brod",)}, {}),
    ({"titel": "Das Schloss"}, {}),
    ({"titel": None}, {}),
    ({}, {"titel": None}),
    ({"titel": None}, {"titel": None}),
    ({"reihe": "Werke", "band": "1"}, {"reihe": "Werke", "band": "2"}),
    ({"reihe": "Werke", "band": "1."}, {"reihe": "Werke", "band": "2."}),
    ({"titel": "Der Prozess: Erster Teil"}, {"titel": "Der Prozess: Zweiter Teil"}),
])
def test_kein_buch_wird_geraten(alt, neu):
    anders = _buch("alt", gruende=[VORGEMERKT], isbn="9783000000027", **alt)
    assert not _gruende(anders, _neu(**neu))


def test_zwei_scans_sperren_sich_nicht_gegenseitig():
    eins, zwei = _buch("eins"), _buch("zwei")
    assert not _gruende(eins, zwei, vom_scan=("eins", "zwei"))
    # Auch nicht über die Gründe, die sie von einem dritten haben
    gesperrt_durch_alt = {
        n: _buch(n, gruende=[Grund(Art.PERSOENLICH, T, "regel", "persoenlich/zweitexemplar/alt")])
        for n in ("eins", "zwei")}
    assert not _gruende(*gesperrt_durch_alt.values(), vom_scan=("eins", "zwei"))


def test_ein_behaltenes_zweites_exemplar_sperrt_andere_aber_nie_sein_vorbild():
    vorbild = _buch("alt", gruende=[VORGEMERKT])
    behalten = _buch(
        "eins", gruende=[Grund(Art.PERSOENLICH, T, "regel", "persoenlich/zweitexemplar/alt")],
        entscheidung=Entscheidung(Entscheidungsart.BEHALTEN, T + timedelta(hours=1)))
    ergebnis = _gruende(vorbild, behalten, _buch("zwei"), vom_scan=("alt", "eins", "zwei"))
    assert "alt" not in ergebnis
    assert sorted(g.ausloeser for g in ergebnis["zwei"]) == [
        "persoenlich/zweitexemplar/alt", "unbestimmt/zweitexemplar/eins"]


def test_ein_selbst_vorgemerktes_zweites_exemplar_sperrt_auch_sein_vorbild():
    eins = _buch("eins", gruende=[
        Grund(Art.PERSOENLICH, T, "regel", "persoenlich/zweitexemplar/zwei"),
        Grund(Art.BIBLIOPHIL, T, "hand", "ereignis-2")])
    ergebnis = _gruende(eins, _buch("zwei"), vom_scan=("eins", "zwei"))
    assert [g.ausloeser for g in ergebnis["zwei"]] == ["bibliophil/zweitexemplar/eins"]


def _wartet(*buecher, vom_scan=("neu",)) -> set:
    return wartende_zweitexemplare(_bestand(buecher, vom_scan))


@pytest.mark.parametrize("alt", [{}, {"isbn": None}])
def test_wartet_solange_ein_gleiches_buch_nicht_geprueft_ist(alt):
    assert _wartet(_buch("alt", offen=True, **alt), _neu()) == {"neu"}


FREI = {"gruende": [VORGEMERKT], "entscheidung": Entscheidung(
    Entscheidungsart.DOCH_VERKAUFEN, T + timedelta(hours=1), frozenset({Art.PERSOENLICH}))}


def test_wartet_auch_auf_ein_freigegebenes_dessen_antwort_aussteht():
    assert _wartet(_buch("alt", offen=True, **FREI), _neu()) == {"neu"}


@pytest.mark.parametrize("alt", [
    {},  # geprüft
    {"hindernis": True},  # darauf folgt nichts mehr
    {"offen": True, "titel": "Das Schloss", "isbn": "9783000000027"},
    {"offen": True, "titel": None, "isbn": None},  # noch nicht gelesen: nichts zu vergleichen
])
def test_wartet_nicht(alt):
    assert not _wartet(_buch("alt", **alt), _neu())


def test_auch_ein_zweites_mit_hindernis_wartet():
    assert _wartet(_buch("alt", offen=True), _neu(hindernis=True)) == {"neu"}


def test_gleiche_isbn_wartet_ohne_scan_titel_und_autor_nur_mit():
    assert _wartet(_buch("alt", offen=True), _buch("neu"), vom_scan=()) == {"neu"}
    alt = _buch("alt", offen=True, isbn=None)
    assert not _wartet(alt, _buch("neu"), vom_scan=())
    assert _wartet(alt, _buch("neu")) == {"neu"}
    assert not _wartet(_buch("neu", offen=True))  # nicht auf sich selbst


def test_gewartet_wird_auf_den_pruefstand_nie_auf_ein_warten():
    offen = _buch("drei", offen=True, titel="Anders")
    mitte = _buch("zwei")  # wartet auf „drei“ über die ISBN
    ende = _buch("eins", isbn=None)  # gleicht nur „zwei“, und das ist selbst geprüft
    assert _wartet(ende, mitte, offen, vom_scan=("eins", "zwei")) == {"zwei"}


def test_der_zeitpunkt_ist_der_juengere():
    (grund,) = _gruende(_buch("alt", gruende=[VORGEMERKT], minuten=9), _neu())["neu"]
    assert grund.zeitpunkt == T + timedelta(minutes=9)


# --- Paare, die „Umgestellt oder doppelt“ für die Sperre als gleich führt


def test_ein_gleich_gefuehrtes_paar_wird_gesperrt_auch_ohne_scan_und_isbn():
    buecher = _bestand(
        [_buch("alt", gruende=[VORGEMERKT], isbn=None), _neu(isbn=None)], vom_scan=())
    assert zweitexemplar_gruende(buecher) == {}
    (grund,) = zweitexemplar_gruende(buecher, [("neu", "alt")])["neu"]
    assert grund.ausloeser == "persoenlich/zweitexemplar/alt" and grund.beleg
    # Die Reihenfolge im Paar sagt nichts
    assert list(zweitexemplar_gruende(buecher, [("alt", "neu")])) == ["neu"]
    assert zweitexemplar_gruende(buecher, [("neu", "gibt-es-nicht")]) == {}


def test_ein_gleich_gefuehrtes_paar_wartet_auf_die_pruefung_des_anderen():
    buecher = _bestand([_buch("alt", offen=True, isbn=None), _neu(isbn=None)], vom_scan=())
    assert wartende_zweitexemplare(buecher, [("neu", "alt")]) == {"neu"}


def test_wer_nur_zurueckgestellt_ist_sperrt_kein_zweites():
    alt = _buch("alt")
    alt = replace(alt, angaben=replace(alt.angaben, zurueckgestellt=True))
    assert _gruende(alt, _neu()) == {}


def test_die_abgetrennte_haelfte_uebernimmt_die_gruende_auch_nach_doch_verkaufen():
    """Die Entscheidung fiel, als beide noch ein Buch waren: Welches sie meinte, weiß niemand."""
    frei = Entscheidung(Entscheidungsart.DOCH_VERKAUFEN, T + timedelta(hours=1),
                        frozenset({Art.PERSOENLICH}))
    buecher = _bestand(
        [_buch("alt", gruende=[VORGEMERKT], entscheidung=frei, isbn=None), _neu(isbn=None)],
        vom_scan=())
    assert zweitexemplar_gruende(buecher, [("neu", "alt")]) == {}
    ergebnis = zweitexemplar_gruende(buecher, [("neu", "alt")], getrennt=[("neu", "alt")])
    (grund,) = ergebnis["neu"]
    assert grund.ausloeser == "persoenlich/zweitexemplar/alt" and list(ergebnis) == ["neu"]
    # Auch das Entscheiden zur neuen Hälfte wirkt: Sie bleibt nur bis dahin gesperrt
    assert gesperrt(Sperrangaben(Status.OFFEN, ergebnis["neu"], geprueft=True))


def test_ohne_eigenen_grund_gibt_das_trennen_nichts_weiter():
    buecher = _bestand([_buch("alt", isbn=None), _neu(isbn=None)], vom_scan=())
    assert zweitexemplar_gruende(buecher, getrennt=[("neu", "alt")]) == {}
    assert zweitexemplar_gruende(buecher, getrennt=[("neu", "gibt-es-nicht")]) == {}
