"""Vom Rücken, aus dem Katalog, von den Seiten und aus der Einordnung: was davon gilt."""
from datetime import datetime, timezone

import pytest

from kolophon_core.ki_angaben import SEITEN, ki_angaben, seiten_zusammen, wahl_widerlegt
from kolophon_core.korrekturen import Ereignis, aktueller_stand

T = datetime(2030, 1, 1, tzinfo=timezone.utc)


def seite(**werte):
    return {"titel": None, "autoren": [], "verlag": None, "auflage": None,
            "erscheinungsjahr": None, "druckjahr": None, "isbn_text": None,
            "sprache": None, **werte}


def stand(**angaben):
    werte = {"ruecken": {}, "ausgabe": None, "seiten": {}, **angaben}
    return {n: a.wert for n, a in aktueller_stand(ki_angaben("e1", T, **werte), ()).items()}


def test_das_impressum_geht_vor_und_leeres_gewinnt_nicht():
    assert SEITEN == ("impressum", "vorderseite", "rueckseite", "ruecken")
    werte, isbn = seiten_zusammen([
        ("ruecken", seite(titel="Vom Ruecken", verlag="Ruecken Verlag", sprache="de")),
        ("vorderseite", seite(titel="Von Vorne", autoren=["A", " "])),
        ("impressum", seite(titel="  ", verlag="Impressum Verlag", isbn_text="978-3-00-000001-0",
                            erscheinungsjahr=1998, druckjahr=999)),
    ])
    assert werte == {"titel": "Von Vorne", "autoren": ("A",), "verlag": "Impressum Verlag",
                     "erscheinungsjahr": 1998, "sprache": "de", "isbn": "9783000000010"}
    assert isbn == "9783000000010"


def test_nur_das_impressum_nennt_die_isbn_fuer_den_katalog():
    werte, isbn = seiten_zusammen([("rueckseite", seite(isbn_text="9783000000010"))])
    assert (werte, isbn) == ({"isbn": "9783000000010"}, None)


def test_gleiche_seiten_bleiben_in_ihrer_reihenfolge():
    werte, _ = seiten_zusammen([("impressum", seite(titel="Erste")),
                                ("impressum", seite(titel="Zweite"))])
    assert werte["titel"] == "Erste"


def test_ausgabe_vor_ruecken_und_seiten_vor_ausgabe():
    ruecken = {"titel": "Rücken", "autor": "A B; C D", "verlag": "R", "sprache": "de-AT",
               "schrift": "latein"}
    ausgabe = {"ausgabe": "a1", "titel": "Katalog", "verlag": "K", "autoren": [], "reihe": None,
               "erscheinungsjahr": 1998}
    werte = stand(ruecken=ruecken, ausgabe=ausgabe, seiten={"verlag": "S"})
    assert werte["titel"] == "Katalog" and werte["verlag"] == "S"
    assert werte["autoren"] == ("A B", "C D")  # die leere Liste des Katalogs ersetzt nichts
    assert (werte["sprache"], werte["schrift"], werte["ausgabe"],
            werte["erscheinungsjahr"]) == ("de", "latein", "a1", 1998)
    assert "reihe" not in werte and "widmung" not in werte and "gattung" not in werte


def test_die_einordnung_nennt_gattung_und_merkmale_auch_eine_der_alten_form():
    werte = stand(einordnung={"gattung": "sachbuch", "merkmale": ["buchclub"],
                              "hinweise": [{"art": "persoenlich"}]})
    assert (werte["gattung"], werte["merkmale"]) == ("sachbuch", ("buchclub",))
    assert set(werte) == {"gattung", "merkmale"}


def test_ein_mensch_schlaegt_die_einordnung():
    angaben = ki_angaben("e1", T, ruecken={}, ausgabe=None, seiten={},
                         einordnung={"gattung": "sachbuch", "merkmale": []})
    ereignis = Ereignis("v1", "g", T.replace(year=2029), "gattung", "fachbuch")
    assert aktueller_stand(angaben, [ereignis])["gattung"].wert == "fachbuch"


def von_hand(feld, wert, kennung=None):
    return Ereignis(kennung or feld, "g1", T, feld, wert)


@pytest.mark.parametrize("ereignisse, widerlegt", [
    ([], False),
    ([("titel", "Anders")], True),
    ([("autoren", ("Wer anders",))], True),
    ([("titel", None)], True),
    ([("erscheinungsjahr", 1977), ("verlag", "V"), ("isbn", None)], False),
    ([("sprache", "fr"), ("reihe", "R"), ("band", "2"), ("originaltitel", "O"), ("auflage", "3")], False),
    # Eine gescannte ISBN rettet die Ausgabe nur, wenn es ihre ist
    ([("titel", "Anders"), ("isbn_gescannt", "9783000000010")], False),
    ([("titel", "Anders"), ("isbn_gescannt", "9783000000027")], True),
])
def test_eine_berichtigung_widerlegt_die_gewaehlte_ausgabe(ereignisse, widerlegt):
    ausgabe = {"ausgabe": "a1", "isbn": "9783000000010"}
    assert wahl_widerlegt(ausgabe, [von_hand(*e) for e in ereignisse]) is widerlegt


def test_ein_von_hand_geleerter_scan_rettet_die_ausgabe_nicht():
    spaeter = Ereignis("leer", "g1", T.replace(year=2031), "isbn", None)
    ereignisse = [von_hand("isbn_gescannt", "9783000000010"), spaeter, von_hand("titel", "Anders")]
    assert wahl_widerlegt({"ausgabe": "a1", "isbn": "9783000000010"}, ereignisse)


def test_eine_bestaetigte_ausgabe_ist_keine_berichtigung():
    bestaetigt = [von_hand("ausgabe", "a1", "k"), von_hand("titel", "Katalog", "k")]
    spaeter = [*bestaetigt, von_hand("titel", "Anders")]
    ausgabe = {"ausgabe": "a1", "isbn": None}
    assert not wahl_widerlegt(ausgabe, bestaetigt)
    assert not wahl_widerlegt(ausgabe, spaeter)
