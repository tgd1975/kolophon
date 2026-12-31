"""Lockerere Fassungen einer Katalogsuche: Aus dem Gelesenen wird nur weggelassen (Issue 35)."""
import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from kolophon_core.suchfassungen import (
    Fassung, anderer_band, fassungen, nachname, titel_bereinigt,
)

NICHTSSAGEND = ("der", "die", "das", "und", "gesammelte", "werke", "gedichte", "roman")


@pytest.mark.parametrize("gelesen, bereinigt", [
    ("Die Papierstadt 2. Band", "Die Papierstadt"),
    ("2. Bd. Die Papierstadt", "Die Papierstadt"),
    ("Die Papierstadt, Band 2", "Die Papierstadt"),
    ("Die Papierstadt Bd.2", "Die Papierstadt"),
    ("Die Papierstadt Band II", "Die Papierstadt"),
    ("Die Papierstadt Zweiter Teil", "Die Papierstadt"),
    ("Band 2: Die Papierstadt", "Die Papierstadt"),
    ("Die Papierstadt Teil 1 und 2", "Die Papierstadt"),
    ("Die Papierstadt Bd. 1-3", "Die Papierstadt"),
    ("Die Papierstadt Vol. 2", "Die Papierstadt"),
    ("Die Papierstadt (tome 2)", "Die Papierstadt"),
    ("Die Papierstadt [Roman]", "Die Papierstadt"),
    ("Die Papierstadt / The Paper City", "Die Papierstadt"),
    ("Die Papierstadt = The Paper City", "Die Papierstadt"),
    ("Die Papierstadt – Eine Reise", "Die Papierstadt"),
    ("Die Papierstadt - Eine Reise", "Die Papierstadt"),
    ("Die Papierstadt: Eine Reise", "Die Papierstadt"),
    ("Die Papierstadt · Eine Reise", "Die Papierstadt"),
])
def test_bandangabe_und_untertitel_fallen_weg(gelesen, bereinigt):
    assert titel_bereinigt(gelesen) == bereinigt


@pytest.mark.parametrize("titel", [
    "1984", "Fahrenheit 451", "Catch-22", "Das blaue Band", "Die zweite Haut", "Richard III",
    "Der Teil und das Ganze", "Band of Brothers", "Die 13 Monate", "Er/Sie", "12:00 mittags",
])
def test_was_keine_bandangabe_ist_bleibt(titel):
    assert titel_bereinigt(titel) == titel


@pytest.mark.parametrize("titel", [None, "", "Band 2", "(Roman)", "– / –", "2. Bd."])
def test_bleibt_nichts_uebrig_gibt_es_keinen_titel(titel):
    assert titel_bereinigt(titel) is None


@pytest.mark.parametrize("gelesen, name", [
    ("Aurelia Fantasius (Hg.)", "Fantasius"),
    ("Aurelia Fantasius Hg.", "Fantasius"),
    ("Hrsg. von Aurelia Fantasius", "Fantasius"),
    ("Aurelia Fantasius, Hrsg.", "Fantasius"),
    ("Aurelia Fantasius [ed.]", "Fantasius"),
    ("Fantasius/Erfunden", "Fantasius"),
    ("Aurelia Fantasius · Bert Erfunden", "Fantasius"),
    ("Aurelia Fantasius & Bert Erfunden", "Fantasius"),
    ("Aurelia Fantasius und Bert Erfunden", "Fantasius"),
    ("Aurelia Fantasius - Bert Erfunden", "Fantasius"),
    ("Aurelia Fantasius, Bert Erfunden", "Fantasius"),
    ("Fantasius, Aurelia", "Fantasius"),
    ("Aurelia von Fantasius", "Fantasius"),
    ("A. B. Fantasius", "Fantasius"),
    ("Fantasius A. B.", "Fantasius"),
    ("Aurelia Fantasius u. a.", "Fantasius"),
    ("Aurelia Fantasius et al.", "Fantasius"),
    ("Aurelia Fantasius jun.", "Fantasius"),
    ("Ed Fantasius", "Fantasius"),
    ("Aurelia Fantasius-Erfunden", "Fantasius-Erfunden"),
])
def test_vom_autor_bleibt_der_nachname_des_ersten(gelesen, name):
    assert nachname(gelesen) == name


@pytest.mark.parametrize("autor", [None, "", "(Hg.)", "A. B.", "Hrsg."])
def test_ohne_namen_kein_nachname(autor):
    assert nachname(autor) is None


def _fassungen(titel, autor):
    return fassungen(titel, autor, nichtssagend=NICHTSSAGEND, woerter_mindestens=2)


def test_erst_mit_nachname_dann_ohne_autor():
    assert _fassungen("Die Gezeiten der Papierstadt 2. Band", "Aurelia Fantasius (Hg.)") == (
        Fassung("Die Gezeiten der Papierstadt", "Fantasius"),
        Fassung("Die Gezeiten der Papierstadt", None),
    )


@pytest.mark.parametrize("titel", [
    "Die Papierstadt",  # nur ein Wort, das etwas sagt
    "Gesammelte Werke", "Die Gedichte", "Der Roman und die Gedichte", "1984 2000",
])
def test_ohne_autor_nur_wenn_der_titel_genug_sagt(titel):
    assert _fassungen(titel, "Aurelia Fantasius") == (Fassung(titel, "Fantasius"),)


def test_nie_dieselbe_suche_wie_die_genaue():
    assert _fassungen("Gezeiten Papierstadt", "Fantasius") == (Fassung("Gezeiten Papierstadt", None),)
    assert _fassungen("Gezeiten Papierstadt", None) == ()
    assert _fassungen("Gezeiten  Papierstadt", " Fantasius ") == (Fassung("Gezeiten Papierstadt", None),)


def test_ohne_titel_keine_fassung():
    assert _fassungen(None, "Aurelia Fantasius") == ()
    assert _fassungen("Band 2", "Aurelia Fantasius") == ()


def _woerter(text):
    return re.findall(r"\w+", text or "")


_STUECKE = st.lists(st.sampled_from([
    "Papierstadt", "Gezeiten", "Band", "Teil", "2.", "II", "(", ")", "[", "]", "/", "-", "–", ":",
    "Hg.", "und", "&", "·", ",", "von", "u. a.", "A.", "Fantasius", "",
]) | st.text(max_size=8), max_size=10).map(" ".join)


@given(_STUECKE)
def test_es_wird_nur_weggelassen(text):
    """Kein Wort kommt dazu, keines wird geändert, und ein zweites Bereinigen ergibt nichts Neues."""
    for ergebnis in (titel_bereinigt(text), nachname(text)):
        rest = iter(_woerter(text))
        assert all(wort in rest for wort in _woerter(ergebnis)), (text, ergebnis)
    einmal = titel_bereinigt(text)
    assert titel_bereinigt(einmal) == einmal


@pytest.mark.parametrize("gelesen, ausgabe, zaehlung, anderer", [
    ("Die Flut 2. Band", "Die Flut", ["Band 1"], True),
    ("Die Flut 2. Band", "Die Flut", ["Band 2"], False),
    ("Die Flut Band II", "Die Flut", ["2"], False),
    ("Die Flut Zweiter Band", "Die Flut", ["Band 3"], True),
    ("Die Flut Bd. 2", "Die Flut", ["III."], True),
    ("Die Flut (Band 2)", "Die Flut", ["[1]"], True),
    ("Die Flut Band 2", "Die Flut Band 1", [], True),  # der Band steht im Titel der Ausgabe
    ("Die Flut Band 2", "Die Flut", ["1-3"], False),
    ("Die Flut Teil 1 und 2", "Die Flut", ["2"], False),
    ("Die Flut Band 2", "Die Flut", ["Teil 1", "Band 2"], False),
    ("Die Flut Band 2", "Die Flut", [], False),  # die Ausgabe nennt keinen
    ("Die Flut Band 2", "Die Flut 1914", ["Anhang"], False),
    ("Die Flut", "Die Flut", ["Band 1"], False),  # keiner gelesen
    ("Die Flut Band 2", "Die Flut", ["ıv"], False),  # kein römisches i, kein Absturz
])
def test_widerspruch_zwischen_gelesenem_und_genanntem_band(gelesen, ausgabe, zaehlung, anderer):
    assert anderer_band(gelesen, ausgabe, zaehlung) == anderer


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
    assert anderer_band("Die Flut 2. Band", "Die Ebbe", (), reihe, band) == anderer
