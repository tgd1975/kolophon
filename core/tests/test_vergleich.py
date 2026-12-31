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


@pytest.mark.parametrize(
    "titel, erwartet",
    [
        ("\u01fd", "ae"),  # ǽ zerfällt erst in æ
        ("\U0001d6e2", "\u03b1"),  # mathematisches großes Alpha
        ("\U0001d4d0", "a"),  # mathematisches Schreibschrift-A
        ("\u0438\u0301\u043c\u044f", "имя"),  # Betonungszeichen trennt das Wort nicht
        # Zwischen zwei Hangul-Zeichen fällt ein Akzent weg, dann setzen sie sich zusammen
        ("\u314b\u0301\uffd3", "\ucfe0"),
    ],
)
def test_form_bleibt_beim_zweiten_mal_gleich(titel, erwartet):
    assert vergleichsform(titel) == erwartet
    assert vergleichsform(erwartet) == erwartet


def test_vokalzeichen_gehoeren_zum_wort():
    # Devanagari: „ki“ mit kurzem und mit langem i sind verschiedene Wörter
    kurz, lang = vergleichsform("\u0915\u093f"), vergleichsform("\u0915\u0940")
    assert kurz != lang and " " not in kurz + lang


@pytest.mark.parametrize("text", ["\u0482\u0483", "a\u0482\u0301\u0483", "\u0482\u0488"])
def test_tausenderzeichen_bleibt_stabil(text):
    einmal = vergleichsform(text)
    assert vergleichsform(einmal) == einmal
