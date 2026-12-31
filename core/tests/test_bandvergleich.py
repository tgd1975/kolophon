"""Welche Bände ein Titel und eine Ausgabe nennen (Issue 35)."""
import pytest
from hypothesis import given
from hypothesis import strategies as st

from kolophon_core.bandvergleich import anderer_band, bandnummern


def _ausgabe(titel="Die Flut", zaehlung=(), reihe=None, band=None):
    return {"titel": titel, "bandzaehlung": list(zaehlung), "reihe": reihe, "band": band}


@pytest.mark.parametrize("titel, nummern", [
    ("Die Flut 2. Band", {2}), ("Die Flut Zweiter Teil", {2}), ("Die Flut Vol. II", {2}),
    # Was das Bereinigen sonst wegwirft
    ("Die Flut (2)", {2}), ("Die Flut [II]", {2}), ("Die Flut - 2", {2}), ("Die Flut – II", {2}),
    ("Die Flut – II. Die Ebbe", {2}), ("Die Flut (Band II)", {2}), ("2. Band: Die Flut", {2}),
    ("Die Flut / The Tide 2", {2}),
    # Nachgestellt
    ("Die Flut 2", {2}), ("Die Flut III", {3}),
    # So verzeichnet die BnF
    ("La marée. 2, Le reflux", {2}), ("La marée. II, Le reflux", {2}),
    # Keine Bandnummern
    ("Die Flut (1914)", set()), ("Die Flut – 1914–18", set()), ("Die Flut 1984", set()),
    ("Die Flut – What I saw", set()), ("Die Flut – erzählt von V. Niemand", set()),
    ("1984", set()), ("Catch-22", set()), ("Die 13 Monate", set()), ("Die zweite Haut", set()),
    (None, set()),
    ("Die Flut (12345)", set()), ("Die Flut – 1914-20145", set()),  # nur ganze Jahreszahlen fallen weg
    ("Area 51 Band 2", {2, 51}),
])
def test_welche_nummern_ein_titel_nennt(titel, nummern):
    assert bandnummern(titel) == nummern


@pytest.mark.parametrize("gelesen, ausgabe, anderer", [
    ("Die Flut 2. Band", _ausgabe(zaehlung=["Band 1"]), True),
    ("Die Flut 2. Band", _ausgabe(zaehlung=["Band 2"]), False),
    ("Die Flut Band II", _ausgabe(zaehlung=["2"]), False),
    ("Die Flut Zweiter Band", _ausgabe(zaehlung=["Band 3"]), True),
    ("Die Flut Bd. 2", _ausgabe(zaehlung=["III."]), True),
    ("Die Flut (Band 2)", _ausgabe(zaehlung=["[1]"]), True),
    ("Die Flut (2)", _ausgabe(zaehlung=["Band 1"]), True),
    ("Die Flut – II", _ausgabe("Die Flut 1"), True),  # nachgestellt im Titel der Ausgabe
    ("Die Flut Band 2", _ausgabe("Die Flut Band 1"), True),
    ("Die Flut Tome 1", _ausgabe("La marée. 2, Le reflux"), True),
    ("Die Flut Band 2", _ausgabe(zaehlung=["1-3"]), False),
    ("Die Flut Teil 1 und 2", _ausgabe(zaehlung=["2"]), False),
    ("Die Flut Band 2", _ausgabe(zaehlung=["Teil 1", "Band 2"]), False),
    # Römisch: die Ziffer davor zieht ab
    ("Die Flut Band IV", _ausgabe(zaehlung=["4"]), False),
    ("Die Flut Band IX", _ausgabe(zaehlung=["9"]), False),
    ("Die Flut Band 2", _ausgabe(), False),  # die Ausgabe nennt keinen
    ("Die Flut Band 2", _ausgabe("Die Flut 1914", ["Anhang"]), False),
    ("Die Flut", _ausgabe(zaehlung=["Band 1"]), False),  # keiner gelesen
    ("Die Flut Band 2", _ausgabe(zaehlung=["ıv"]), False),  # kein römisches i, kein Absturz
])
def test_widerspruch_zwischen_gelesenem_und_genanntem_band(gelesen, ausgabe, anderer):
    assert anderer_band(gelesen, ausgabe) == anderer


@pytest.mark.parametrize("gelesen, ausgabe, anderer", [
    # Nennen beide eine Bandangabe, zählen die übrigen Zahlen nicht: VI ist hier kein Band
    ("Heinrich VI, 2. Teil", _ausgabe("Heinrich VI", ["1. Teil"]), True),
    ("Heinrich VI, 2. Teil", _ausgabe("Heinrich VI", ["2. Teil"]), False),
    ("Heinrich VI, 2. Teil", _ausgabe("Heinrich VI"), False),
    ("Heinrich VI, 2. Teil", _ausgabe("Heinrich VI Teil 1"), True),
    ("Die Flut Band 1 (2. Auflage)", _ausgabe(zaehlung=["Band 2"]), True),
    ("Die Flut Band 1 – 2 Novellen", _ausgabe(zaehlung=["2"]), True),
    ("Die Flut Band 1 (Reihe 2)", _ausgabe(zaehlung=["2"]), True),
    ("Die Flut Band 1", _ausgabe("Die Flut (2. Auflage)", ["Band 2"]), True),
    ("Die Flut Band 1 (2. Auflage)", _ausgabe("La marée. 2, Le reflux"), True),
    ("Die Flut Band 1 (2. Auflage)", _ausgabe("Die Ebbe", reihe="Die Flut", band="Band 2"), True),
    # Nennt nur eine Seite eine, zählen alle Zahlen
    ("Die Flut (2)", _ausgabe(zaehlung=["Band 2"]), False),
    ("Area 51 Band 2", _ausgabe("Area 51", ["Band 2"]), False),
    ("Area 51 Band 2", _ausgabe("Area 51", ["Band 1"]), True),
])
def test_ausdrueckliche_bandangaben_gehen_vor(gelesen, ausgabe, anderer):
    assert anderer_band(gelesen, ausgabe) == anderer


@pytest.mark.parametrize("reihe, band, anderer", [
    # Heißt die Reihe wie das Werk, zählt ihre Nummer die Bände
    ("Die Flut", "Band 6", True),
    ("die Flut", "6", True),
    ("Die Flut", "Band 2", False),
    # Sonst ist es die Nummer einer Verlagsreihe und sagt nichts
    ("Erfundene Taschenbücher", "Band 6", False),
    (None, "Band 6", False),
])
def test_die_reihennummer_zaehlt_nur_wenn_die_reihe_das_werk_ist(reihe, band, anderer):
    ausgabe = _ausgabe("Die Ebbe", reihe=reihe, band=band)
    assert anderer_band("Die Flut 2. Band", ausgabe) == anderer


@given(st.lists(st.sampled_from(["Band", "Teil", "2", "II", "ıv", "İ", "erſter", "vİerte", "Fünfter", "1-3",
                                 "9-2", "(", ")", "–", ".", ","]) | st.text(max_size=6), max_size=8).map(" ".join))
def test_kein_titel_bringt_den_vergleich_zum_absturz(text):
    anderer_band(text, _ausgabe(text, [text], text, text))
