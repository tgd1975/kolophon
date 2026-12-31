"""Vom Rücken, aus dem Katalog, von den Seiten und aus der Einordnung: was davon gilt."""
from datetime import datetime, timezone

from kolophon_core.ki_angaben import SEITEN, ki_angaben, seiten_zusammen
from kolophon_core.korrekturen import Ereignis, aktueller_stand
from kolophon_core.vertragsfelder import buch_aus_angaben

T = datetime(2030, 1, 1, tzinfo=timezone.utc)


def seite(**werte):
    return {"titel": None, "autoren": [], "verlag": None, "auflage": None,
            "erscheinungsjahr": None, "druckjahr": None, "isbn_text": None,
            "widmung_handschriftlich": None, "sprache": None, **werte}


def stand(**angaben):
    werte = {"ruecken": {}, "ausgabe": None, "seiten": {}, "treffer": None, **angaben}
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
    werte = stand(ruecken=ruecken, ausgabe=ausgabe, seiten={"verlag": "S"}, treffer=1)
    assert werte["titel"] == "Katalog" and werte["verlag"] == "S"
    assert werte["autoren"] == ("A B", "C D")  # die leere Liste des Katalogs ersetzt nichts
    assert (werte["sprache"], werte["schrift"], werte["ausgabe"], werte["katalogtreffer"],
            werte["erscheinungsjahr"]) == ("de", "latein", "a1", 1, 1998)
    assert "reihe" not in werte and "widmung" not in werte and "gattung" not in werte


def test_die_einordnung_nennt_gattung_und_merkmale_die_widmung_kommt_von_den_seiten():
    werte = stand(widmung_gesehen=True,
                  einordnung={"gattung": "sachbuch", "merkmale": ["buchclub"], "hinweise": []})
    assert (werte["gattung"], werte["merkmale"], werte["widmung"]) == (
        "sachbuch", ("buchclub",), True)


def test_fruehere_einordnungen_lassen_nur_bleibende_merkmale_zurueck():
    fruehere = [{"gattung": "lexikon", "merkmale": ["sammlung", "buchclub"]},
                {"gattung": "kunstband", "merkmale": "kein Feld"}, {}]
    angaben = ki_angaben("e1", T, ruecken={}, ausgabe=None, seiten={}, treffer=None,
                         einordnung={"gattung": None, "merkmale": []}, fruehere=fruehere)
    buch = buch_aus_angaben("e1", angaben, ())
    assert (buch.gattung, buch.merkmale) == (None, frozenset({"sammlung"}))
    # ohne brauchbare neue Antwort bleibt nur das Bleibende, nie die alte Gattung
    angaben = ki_angaben("e1", T, ruecken={}, ausgabe=None, seiten={}, treffer=None,
                         fruehere=fruehere)
    stand_ = aktueller_stand(angaben, ())
    assert "gattung" not in stand_ and stand_["merkmale"].wert == ("sammlung",)


def test_ein_mensch_schlaegt_die_einordnung():
    angaben = ki_angaben("e1", T, ruecken={}, ausgabe=None, seiten={}, treffer=None,
                         einordnung={"gattung": "sachbuch", "merkmale": []})
    ereignis = Ereignis("v1", "g", T.replace(year=2029), "gattung", "fachbuch")
    assert aktueller_stand(angaben, [ereignis])["gattung"].wert == "fachbuch"


def test_eine_fruehere_einordnung_ersetzt_die_geltende_nicht():
    """Die frühere ordnet sich davor ein: Es gilt die neue, das Bleibende kommt dazu."""
    angaben = ki_angaben("e1", T, ruecken={}, ausgabe=None, seiten={}, treffer=None,
                         einordnung={"gattung": None, "merkmale": ["buchclub"]},
                         fruehere=[{"merkmale": ["sammlung"]}])
    assert aktueller_stand(angaben, ())["merkmale"].wert == ("buchclub",)
    assert buch_aus_angaben("e1", angaben, ()).merkmale == {"buchclub", "sammlung"}
