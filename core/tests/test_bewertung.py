from datetime import datetime, timedelta, timezone

import pytest

from kolophon_core.besondere import Art, Hinweis
from kolophon_core.bewertung import bewerte_exemplar
from kolophon_core.korrekturen import Ereignis, KiAngabe
from kolophon_core.status import Status
from kolophon_core.vertragsfelder import buch_aus_angaben

T = datetime(2030, 1, 1, tzinfo=timezone.utc)
ISBN = "9783000000010"
HINWEIS = Hinweis(Art.SELTEN, "g", "b", 0.3)


def ki(feld, wert, minuten=0):
    return KiAngabe(f"ki-{minuten}", T + timedelta(minutes=minuten), feld, wert)


def von_hand(feld, wert, minuten=1):
    return Ereignis(f"m-{feld}-{minuten}", "g", T + timedelta(minutes=minuten), feld, wert)


def test_vertragsfelder_werden_zum_buch():
    buch = buch_aus_angaben("e1", [
        ki("titel", "Nebelsee"), ki("autoren", ("Erika Beispiel", "")), ki("sprache", "ger"),
        ki("erscheinungsjahr", 1950), ki("druckjahr", 1980), ki("gattung", "lexikon"),
        ki("merkmale", ("buchclub",)), ki("zustand", "beschaedigt"), ki("signiert", True),
        ki("widmung", "Für M."), ki("themen", ("Imkerei",)), ki("band", "2"),
        ki("reihe", "Lampen"), ki("reihe_baende", 3), ki("katalogtreffer", 0),
    ], [])
    assert (buch.exemplar, buch.titel, buch.autoren, buch.sprache) == ("e1", "Nebelsee", ("Erika Beispiel",), "de")
    assert (buch.jahr, buch.gattung) == (1980, "lexikon")
    assert buch.merkmale == {"buchclub", "beschaedigt", "signiert", "widmung"}
    assert (buch.themen, buch.reihe, buch.band, buch.reihe_baende, buch.katalogtreffer) == (
        ("Imkerei",), "Lampen", "2", 3, 0)


def test_leeres_bleibt_leer():
    buch = buch_aus_angaben("e1", [ki("titel", "???"), ki("autoren", ("—",)), ki("widmung", None),
                                   ki("signiert", None), ki("erscheinungsjahr", None)], [])
    assert (buch.titel, buch.autoren, buch.jahr, buch.merkmale, buch.ohne_isbn) == (
        None, (), None, frozenset(), False)


@pytest.mark.parametrize("feld, wert", [("widmung", True), ("widmung", "Für M."), ("signiert", True),
                                        ("merkmale", ("sammlung",))])
def test_eine_widmung_wird_nie_vergessen(feld, wert):
    spaeter_leer = [ki(feld, wert, 0), ki(feld, None, 5)]
    assert buch_aus_angaben("e1", spaeter_leer, []).merkmale


def test_nur_ein_mensch_streicht_die_widmung():
    buch = buch_aus_angaben("e1", [ki("widmung", "Für M.")], [von_hand("widmung", None)])
    assert buch.merkmale == frozenset()


def test_listen_aus_der_ki_gehen_nicht_verloren():
    """Auch wenn die Pipeline Listen statt Tupel übergibt."""
    buch = buch_aus_angaben("e1", [ki("merkmale", ["sammlung"]), ki("autoren", ["Erika Beispiel"]),
                                   ki("merkmale", [], 5)], [])
    assert buch.merkmale == {"sammlung"} and buch.autoren == ("Erika Beispiel",)


def test_isbn_vom_barcode_geht_vor():
    buch = buch_aus_angaben("e1", [ki("isbn", "9780000000064")], [von_hand("isbn_gescannt", ISBN)])
    assert buch.isbn == ISBN
    ohne = buch_aus_angaben("e1", [], [von_hand("isbn", None)])
    assert ohne.ohne_isbn and ohne.isbn is None


@pytest.fixture
def bewerte(verkaufsregeln, schwellen):
    def bewerte(ki_angaben=(), ereignisse=(), hinweise=(), geprueft=True):
        buch = buch_aus_angaben("e1", ki_angaben, ereignisse)
        return bewerte_exemplar(buch, ki_angaben, ereignisse, hinweise, verkaufsregeln, schwellen,
                                geprueft=geprueft)

    return bewerte


def test_unauffaelliges_buch(bewerte):
    ergebnis = bewerte([ki("gattung", "sachbuch")], [von_hand("isbn_gescannt", ISBN)])
    assert (ergebnis.weg.weg, ergebnis.status, ergebnis.freigabe.darf) == (
        Status.VERKAUFEN, Status.VERKAUFEN, True)
    assert ergebnis.angaben.status == Status.VERKAUFEN and ergebnis.isbn_gescannt == ISBN


def test_ohne_menschlichen_status_folgt_er_dem_weg(bewerte):
    """contracts/: Ein von Hand gesetzter Status geht vor, auch „offen“."""
    spenden = [ki("merkmale", ("buchclub",))]
    assert bewerte(spenden).status == Status.SPENDEN
    assert bewerte(spenden, [von_hand("status", "offen")]).status == Status.OFFEN
    assert bewerte().status == Status.OFFEN  # kein Weg, kein Status


def test_gesperrt_heisst_ohne_verkaufsweg(bewerte):
    angaben = [ki("merkmale", ("buchclub",))]
    assert bewerte(angaben, hinweise=(HINWEIS,)).weg is None
    behalten = von_hand("entscheidung", ("behalten", None))
    assert bewerte(angaben, [behalten], (HINWEIS,)).weg is None
    doch = von_hand("entscheidung", ("doch_verkaufen", ("selten",)))
    assert bewerte(angaben, [doch], (HINWEIS,)).weg.weg == Status.SPENDEN


def test_isbn_der_ki_gilt_nicht_als_gescannt(bewerte):
    assert bewerte([ki("isbn_gescannt", ISBN), ki("isbn", ISBN)]).isbn_gescannt is None


def test_vorgemerktes_buch_ist_zurueckgehalten(bewerte):
    ergebnis = bewerte([ki("entscheidung", "doch_verkaufen", 9)], hinweise=(HINWEIS,))
    assert ergebnis.status == Status.ZURUECKGEHALTEN and not ergebnis.freigabe.darf


def test_jede_vormerkung_von_hand_ist_ein_hinweis(bewerte):
    marken = [von_hand("vorgemerkt", ("geld", "Liste über 90 Euro"), 1),
              von_hand("vorgemerkt", (None, None), 2)]
    ergebnis = bewerte(ereignisse=marken, hinweise=(HINWEIS,))
    assert sorted(h.art for h in ergebnis.hinweise) == ["geld", "selten", "unbestimmt"]
    teils = von_hand("entscheidung", ("doch_verkaufen", ("unbestimmt", "selten")), 3)
    assert not bewerte(ereignisse=marken + [teils], hinweise=(HINWEIS,)).freigabe.darf
    ganz = von_hand("entscheidung", ("doch_verkaufen", ("geld", "unbestimmt", "selten")), 3)
    assert bewerte(ereignisse=marken + [ganz], hinweise=(HINWEIS,)).freigabe.darf


def test_entscheidung_bestimmt_den_status(bewerte):
    urteil = von_hand("entscheidung", ("behalten", None))
    assert bewerte(ereignisse=[urteil], hinweise=(HINWEIS,)).status == Status.ENTNOMMEN


def test_abgegeben_bleibt_bei_spaeterem_hinweis(bewerte):
    alle = [von_hand("status", "verkaufen", 1), von_hand("status", "abgegeben", 2)]
    ergebnis = bewerte(ereignisse=alle, hinweise=(HINWEIS,))
    assert ergebnis.status == Status.ABGEGEBEN and ergebnis.verlauf.abgelehnt == ()
    assert not ergebnis.freigabe.darf


@pytest.mark.parametrize("jahr", [1900, 2020])
def test_abgegeben_bleibt_bei_geaendertem_weg(bewerte, jahr):
    alle = [von_hand("entscheidung", ("doch_verkaufen", ("selten",)), 1),
            von_hand("status", "abgegeben", 2)]
    ergebnis = bewerte([ki("erscheinungsjahr", jahr)], alle, (HINWEIS,))
    assert ergebnis.status == Status.ABGEGEBEN and ergebnis.verlauf.abgelehnt == ()


def test_ankaufsergebnis(bewerte):
    assert bewerte(ereignisse=[von_hand("angenommen", False)]).angaben.ankauf_gemeldet


def test_bis_zur_pruefung_gibt_es_einen_hinweis_statt_eines_verkaufswegs(bewerte):
    spenden = [ki("merkmale", ("buchclub",))]
    ergebnis = bewerte(spenden, geprueft=False)
    assert (ergebnis.weg.weg, ergebnis.weg.hinweis, ergebnis.weg.regel) == (
        Status.OFFEN, "Prüfung auf besondere Bücher steht aus", None)
    assert ergebnis.status == Status.OFFEN and not ergebnis.freigabe.darf
    assert not ergebnis.angaben.geprueft
    # Ein von Hand gesetzter Status bleibt, die Sperre auch
    assert bewerte(spenden, [von_hand("status", "spenden")], geprueft=False).status == Status.SPENDEN
    gesperrt = bewerte(spenden, hinweise=(HINWEIS,), geprueft=False)
    assert gesperrt.weg is None and gesperrt.status == Status.ZURUECKGEHALTEN


@pytest.mark.parametrize("jahr", [999, 2101, 0, -5, 19500])
def test_unmoegliche_jahre_gelten_als_leer(jahr):
    assert buch_aus_angaben("e1", [ki("erscheinungsjahr", jahr)], []).jahr is None
    assert buch_aus_angaben("e1", [ki("druckjahr", jahr), ki("erscheinungsjahr", 1950)], []).jahr == 1950


@pytest.mark.parametrize("jahr", [1000, 2100])
def test_die_grenzjahre_gelten(jahr):
    assert buch_aus_angaben("e1", [ki("erscheinungsjahr", jahr)], []).jahr == jahr
