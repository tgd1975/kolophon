import pytest
from hypothesis import given, strategies as st

from kolophon_core.vergleich import suchformen, vergleichsform


@pytest.mark.parametrize(
    "titel, sprache, erwartet",
    [
        ("Der Garten der Zahlen", "de", "garten der zahlen"),
        ("Die Brücke!", "de", "brucke"),
        ("Ein Haus am See", "de", "haus am see"),
        ("The Quiet Orchard", "en", "quiet orchard"),
        ("An Atlas of Nothing", "en-GB", "atlas of nothing"),
        ("L'Été des lampes", "fr", "ete des lampes"),
        ("L’Été des lampes", "fr", "ete des lampes"),
        ("Les Lanternes", "fr", "lanternes"),
        ("L'ombra lunga", "it", "ombra lunga"),
        ("Gli specchi", "it", "specchi"),
        ("El jardín vacío", "es", "jardin vacio"),
        ("Las mañanas", "es", "mananas"),
        ("  „Die   Straße“ – Roman. ", "de", "strasse roman"),
        ("Das Œuvre", "de", "oeuvre"),
    ],
)
def test_vergleichsform(titel, sprache, erwartet):
    assert vergleichsform(titel, sprache) == erwartet


def test_artikel_zaehlt_nur_in_seiner_sprache():
    assert vergleichsform("Die Hard Cases", "en") == "die hard cases"
    assert vergleichsform("Der Garten", None) == "der garten"


def test_titel_aus_nur_einem_artikel_bleibt():
    assert vergleichsform("Die", "de") == "die"
    assert vergleichsform("A.B.C. der Tiere", "en") == "a b c der tiere"


def test_kyrillisch_behaelt_j_und_setzt_jo_gleich():
    assert vergleichsform("Мой ёж", "ru") == "мой еж"


def test_suche_findet_original_und_umschrift():
    formen = suchformen("Вымышленский", "ru")
    assert {"вымышленский", "wymyschlenski", "vymyslenskij"} <= formen
    assert "morkaja" in suchformen("Морькая")
    assert "morkaa" in suchformen("Морькая")


@given(st.text(max_size=30), st.sampled_from(["de", "en", "fr", "it", "es", "ru", None]))
def test_form_ist_stabil_ohne_weiteren_artikel(titel, sprache):
    form = vergleichsform(titel, sprache)
    assert form == form.strip()
    assert vergleichsform(form) == form
