import pytest

from kolophon_core.buch import Buch
from kolophon_core.status import Status
from kolophon_core.verkauf import ankaufsgruppe, verkaufsweg
from kolophon_core.verkaufsregeln import verkaufsregeln_lesen

ISBN = "9783000000010"


def buch(**angaben):
    return Buch("e1", **{"sprache": "de", **angaben})


@pytest.mark.parametrize(
    "angaben, weg, regel",
    [
        (dict(isbn=ISBN, gattung="sachbuch", jahr=2010), Status.VERKAUFEN, "sachbuch_mit_isbn"),
        (dict(jahr=2010, gattung="fachbuch"), Status.VERKAUFEN, "sachbuch_mit_isbn"),
        (dict(isbn=ISBN, gattung="belletristik"), Status.VERKAUFEN, "belletristik_mit_isbn"),
        (dict(jahr=1969, gattung="belletristik"), Status.ANTIQUARIAT, "antiquariat"),
        (dict(jahr=2001, gattung="kunstband"), Status.ANTIQUARIAT, "kunstband"),
        # „Sammlung“ und „Erstausgabe möglich“ gibt es nicht mehr: Sie lenken kein Buch um
        (dict(isbn=ISBN, merkmale=frozenset({"erstausgabe_moeglich"})), Status.VERKAUFEN, "isbn_sonst"),
        (dict(isbn=ISBN, merkmale=frozenset({"sammlung"})), Status.VERKAUFEN, "isbn_sonst"),
        (dict(jahr=1969, gattung="lexikon"), Status.SPENDEN, "lexikon_buchclub"),
        (dict(isbn=ISBN, jahr=1970, gattung="lexikon"), Status.VERKAUFEN, "isbn_sonst"),
        (dict(isbn=ISBN, merkmale=frozenset({"buchclub"})), Status.SPENDEN, "lexikon_buchclub"),
        (dict(isbn=ISBN, merkmale=frozenset({"beschaedigt"})), Status.SPENDEN, "beschaedigt"),
        # Beschädigtes wird erst angesehen, wenn es alt oder ein Kunstband ist
        (dict(jahr=1950, merkmale=frozenset({"beschaedigt"})), Status.ANTIQUARIAT, "antiquariat"),
        (dict(isbn=ISBN, gattung="kunstband", merkmale=frozenset({"beschaedigt"})), Status.ANTIQUARIAT, "kunstband"),
        (dict(sprache="ru", jahr=1965, merkmale=frozenset({"beschaedigt"})), Status.ANTIQUARIAT, "fremdsprachig_ohne_isbn"),
        (dict(jahr=1950, merkmale=frozenset({"beschaedigt", "buchclub"})), Status.SPENDEN, "lexikon_buchclub"),
        # Beschädigt, neu und ohne ISBN geht zum Spenden
        (dict(jahr=1970, ohne_isbn=True, merkmale=frozenset({"beschaedigt"})), Status.SPENDEN, "beschaedigt_neu_ohne_isbn"),
        (dict(sprache="ru", jahr=1990, ohne_isbn=True, merkmale=frozenset({"beschaedigt"})), Status.SPENDEN, "beschaedigt_neu_ohne_isbn"),
        # Grenzwert 1970: erst davor gilt „alt“, ab da ist eine ISBN wahrscheinlich
        (dict(jahr=1970, gattung="belletristik"), Status.VERKAUFEN, "belletristik_mit_isbn"),
        (dict(isbn=ISBN, sprache="fr", gattung="belletristik"), Status.VERKAUFEN, "fremdsprachig_mit_isbn"),
        (dict(sprache="ru", jahr=1965), Status.ANTIQUARIAT, "fremdsprachig_ohne_isbn"),
        (dict(sprache="ru", jahr=1990, ohne_isbn=True), Status.ANTIQUARIAT, "fremdsprachig_ohne_isbn"),
        (dict(isbn=ISBN), Status.VERKAUFEN, "isbn_sonst"),
        (dict(isbn=ISBN, sprache="ger", gattung="sachbuch"), Status.VERKAUFEN, "sachbuch_mit_isbn"),
        (dict(isbn=ISBN, sprache="fre"), Status.VERKAUFEN, "fremdsprachig_mit_isbn"),
    ],
)
def test_wege_nach_der_tabelle(verkaufsregeln, schwellen, angaben, weg, regel):
    ergebnis = verkaufsweg(buch(**angaben), verkaufsregeln, schwellen)
    assert (ergebnis.weg, ergebnis.regel) == (weg, regel)
    assert ergebnis.begruendung and ergebnis.hinweis


@pytest.mark.parametrize(
    "angaben",
    [
        dict(),  # weder ISBN noch Jahr
        dict(isbn="9783000000011"),  # ungültige ISBN zählt nicht
        dict(jahr=1990, ohne_isbn=True),  # deutsch ohne ISBN: nicht in der Tabelle
        dict(sprache=None),
    ],
)
def test_ohne_passende_regel_bleibt_es_offen(verkaufsregeln, schwellen, angaben):
    ergebnis = verkaufsweg(buch(**angaben), verkaufsregeln, schwellen)
    assert (ergebnis.weg, ergebnis.regel) == (Status.OFFEN, None)
    assert ergebnis.begruendung


def test_begruendung_nennt_die_tatsachen_je_buch(verkaufsregeln, schwellen):
    alt = verkaufsweg(buch(jahr=1952), verkaufsregeln, schwellen)
    assert "1952" in alt.begruendung and "1970" in alt.begruendung
    club = verkaufsweg(buch(merkmale=frozenset({"buchclub"})), verkaufsregeln, schwellen)
    assert "Buchclub-Ausgabe" in club.begruendung
    neu = verkaufsweg(buch(isbn=ISBN, gattung="sachbuch"), verkaufsregeln, schwellen)
    assert ISBN in neu.begruendung


@pytest.mark.parametrize(
    "regel",
    [
        dict(weg="verkaufen", wenn=[{"isbnn": True}]),  # Tippfehler
        dict(weg="verschenken", wenn=[{"isbn": True}]),
        dict(weg="verkaufen", wenn=[]),
        dict(weg="verkaufen", wenn=[{}]),
        dict(weg="antiquariat", wenn=[{"jahr_vor": "gibt_es_nicht"}]),
        dict(weg="spenden", wenn=[{"jahr_ab": "gibt_es_nicht"}]),
        dict(weg="spenden", wenn=[{"merkmal": ["beschadigt"]}]),
        dict(weg="spenden", wenn=[{"gattung": ["lexika"]}]),
    ],
)
def test_regelleser_weist_fehler_ab(regel):
    daten = {"hauptsprache": "de", "isbn_liste": {"blockgroesse": 100}, "merkmale": {},
             "regel": [{"name": "x", "hinweis": "h", "begruendung": "b", **regel}]}
    with pytest.raises(ValueError):
        verkaufsregeln_lesen(daten)


def test_blockgroesse_kommt_aus_der_konfiguration(verkaufsregeln):
    assert verkaufsregeln.blockgroesse == 100


def test_unbekannte_schwelle_wird_abgewiesen(schwellen):
    daten = {"hauptsprache": "de", "isbn_liste": {"blockgroesse": 100}, "merkmale": {},
             "regel": [{"name": "x", "weg": "antiquariat", "hinweis": "h", "begruendung": "b",
                        "wenn": [{"jahr_vor": "gibt_es_nicht"}]}]}
    with pytest.raises(ValueError):
        verkaufsweg(buch(jahr=1900), verkaufsregeln_lesen(daten), schwellen)


@pytest.mark.parametrize("groesse", [0, 101])
def test_blockgroesse_hoechstens_hundert(groesse):
    daten = {"hauptsprache": "de", "isbn_liste": {"blockgroesse": groesse}, "merkmale": {}, "regel": []}
    with pytest.raises(ValueError):
        verkaufsregeln_lesen(daten)


def test_der_ankauf_wird_je_gattung_ausgewertet():
    assert ankaufsgruppe(Buch("e1", gattung="fachbuch")) == "fachbuch"
    assert ankaufsgruppe(Buch("e1")) == "unbekannt"
