"""Ein Scan am Regal legt ein vorgemerktes Buch ein zweites Mal an (contracts/, „Zweites Exemplar“)."""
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
          offen=False):
    return Regalbuch(
        Buch(kennung, titel=titel, autoren=autoren, sprache=sprache, band=band),
        frozenset({isbn} if isbn else ()),
        Sperrangaben(Status.OFFEN, tuple(gruende), entscheidung=entscheidung, geprueft=not offen),
        kasten, boden, T + timedelta(minutes=minuten), pruefung_offen=offen)


def _gruende(*buecher, vom_scan=("neu",)) -> dict:
    return zweitexemplar_gruende({b.buch.exemplar: b for b in buecher}, vom_scan)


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


def test_nur_was_der_scan_angelegt_hat_bekommt_den_grund():
    alt, zweites = _buch("alt", gruende=[VORGEMERKT]), _buch("neu")
    assert not _gruende(alt, zweites, vom_scan=())
    assert not _gruende(alt, vom_scan=("alt",))  # nicht an sich selbst


@pytest.mark.parametrize("alt, neu", [
    ({}, {}),
    ({"titel": "Prozess", "sprache": None}, {}),
    ({"autoren": ("Kafka, Franz",)}, {}),
    ({"autoren": ()}, {}),  # unbekannt widerspricht nicht
    ({}, {"autoren": ()}),
    ({"autoren": ("Max Brod", "Franz Kafka")}, {}),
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
    ({"band": "1"}, {"band": "2"}),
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
    return wartende_zweitexemplare({b.buch.exemplar: b for b in buecher}, vom_scan)


@pytest.mark.parametrize("alt", [{}, {"isbn": None}])
def test_wartet_solange_ein_gleiches_buch_nicht_geprueft_ist(alt):
    assert _wartet(_buch("alt", offen=True, **alt), _neu()) == {"neu"}


@pytest.mark.parametrize("alt", [
    {},  # geprüft, oder mit Hindernis: Darauf folgt nichts mehr
    {"offen": True, "titel": "Das Schloss", "isbn": "9783000000027"},
    {"offen": True, "titel": None, "isbn": None},  # noch nicht gelesen: nichts zu vergleichen
    {"offen": True, "gruende": [VORGEMERKT], "entscheidung": Entscheidung(
        Entscheidungsart.DOCH_VERKAUFEN, T + timedelta(hours=1), frozenset({Art.PERSOENLICH}))},
])
def test_wartet_nicht(alt):
    assert not _wartet(_buch("alt", **alt), _neu())


def test_nur_was_der_scan_angelegt_hat_wartet():
    assert not _wartet(_buch("alt", offen=True), _buch("neu"), vom_scan=())
    assert not _wartet(_buch("neu", offen=True))  # nicht auf sich selbst


def test_zwei_scans_warten_nicht_aufeinander():
    eins, zwei = _buch("eins", offen=True), _buch("zwei", offen=True)
    assert not _wartet(eins, zwei, vom_scan=("eins", "zwei"))  # jedes wartet nur auf sich
    fertig = _buch("eins")
    assert _wartet(fertig, zwei, vom_scan=("eins", "zwei")) == {"eins"}
