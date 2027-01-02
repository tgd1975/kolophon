from datetime import UTC, datetime, timedelta

import pytest

from kolophon_core.trainingswahrheit import im_pruefteil, platz, stimmt, wahrheit

ZEIT = datetime(2030, 3, 4, tzinfo=UTC)
AUSGABE = {"ausgabe": "a1", "titel": "Der erfundene Garten: Roman", "autoren": ["Erika Erfunden"], "verlag": "Verlag",
           "auflage": None, "erscheinungsjahr": 1998, "isbn": "9783000000003", "quelle": "dnb"}
LESUNG = {"titel": "Der erfundene Garten", "autor": "Erfunden"}


def exemplar(**anders):
    return {"isbn_gescannt": None, "erkennung": "sicher", **anders}


def korrektur(feld, wert, minuten=0):
    return {"feld": feld, "wert": wert, "zeitpunkt": ZEIT + timedelta(minutes=minuten), "ereignis": f"e{minuten}"}


def test_lesung_und_katalog_zusammen_gelten():
    w = wahrheit(exemplar(), AUSGABE, [], [LESUNG])
    assert (w.herkunft, w.ausgabe) == ("katalog", None)


@pytest.mark.parametrize("e, ausgabe, lesung", [
    (exemplar(erkennung="unsicher"), AUSGABE, LESUNG),
    (exemplar(), AUSGABE | {"quelle": "lesung"}, LESUNG),
    (exemplar(), AUSGABE, {"titel": "Ein anderes Buch", "autor": "Erfunden"}),
    (exemplar(), AUSGABE, {"titel": "Der erfundene Garten", "autor": "Jemand"}),
    (exemplar(), AUSGABE, {"titel": "Der erfundene Garten", "autor": None}),
    (exemplar(isbn_gescannt="9783000000010", erkennung="unsicher"), AUSGABE, LESUNG),
    (exemplar(), AUSGABE | {"titel": None}, LESUNG),
    (exemplar(), None, LESUNG),
])
def test_was_nur_die_ki_sagt_gilt_nicht(e, ausgabe, lesung):
    assert wahrheit(e, ausgabe, [], [lesung]) is None


def test_scan_gilt_ohne_lesung():
    w = wahrheit(exemplar(isbn_gescannt=AUSGABE["isbn"], erkennung="unsicher"), AUSGABE, [], [])
    assert (w.herkunft, w.ausgabe) == ("scan", AUSGABE)


def test_der_mensch_geht_vor_und_die_ausgabe_steht_nur_mit_bestaetigung_fest():
    bestaetigt = wahrheit(exemplar(erkennung="unlesbar"), AUSGABE, [korrektur("ausgabe", '"a1"')], [])
    assert (bestaetigt.herkunft, bestaetigt.ausgabe) == ("mensch", AUSGABE)
    hand = AUSGABE | {"ausgabe": "h", "quelle": "hand"}
    berichtigt = wahrheit(exemplar(), hand, [korrektur("ausgabe", '"a1"'), korrektur("titel", '"Neu"', 1)], [])
    assert (berichtigt.herkunft, berichtigt.ausgabe) == ("mensch", None)


def test_andere_korrekturen_bestaetigen_den_titel_nicht():
    hand = AUSGABE | {"quelle": "hand"}
    assert wahrheit(exemplar(), hand, [korrektur("erscheinungsjahr", "1999")], [LESUNG]) is None
    # Ein geleerter Titel ist keine Wahrheit, auch wenn davor einer stand
    leer = [korrektur("titel", '"Alt"'), korrektur("titel", None, 1)]
    assert wahrheit(exemplar(), hand, leer, [LESUNG]) is None


def test_ein_kuerzerer_titel_am_ruecken_ist_richtig():
    w = wahrheit(exemplar(), AUSGABE, [], [LESUNG])
    assert stimmt(LESUNG, w)
    assert stimmt({"titel": "Der erfundene Garten", "autoren": ["E. Erfunden"]}, w)
    assert not stimmt({"titel": None, "autor": None}, w)
    assert not stimmt({"titel": "Der Garten", "autor": "Erfunden"}, w)


def _liste(*zeilen):
    import json
    return json.dumps({"buch": {}, "ausgaben": list(zeilen)})


def _zeile(**anders):
    felder = ("titel", "autoren", "verlag", "auflage", "erscheinungsjahr", "isbn")
    return {n: AUSGABE[n] for n in felder} | anders


def _bestaetigt(**anders):
    ausgabe = AUSGABE | anders
    return wahrheit(exemplar(), ausgabe, [korrektur("ausgabe", '"a1"')], [])


def test_platz_der_bestaetigten_ausgabe():
    fremd = _zeile(titel="Anderes", isbn="9783000000010")
    assert platz(_liste(fremd, _zeile()), _bestaetigt()) == (True, 1)
    assert platz(_liste(fremd), _bestaetigt()) == (True, None), "keine davon ist auch eine richtige Antwort"


def test_ohne_isbn_zaehlen_alle_angaben_auch_gekuerzt():
    lang = "Ein sehr langer erfundener Titel, der in der Liste abgeschnitten wird"
    w = _bestaetigt(isbn=None, titel=lang)
    assert platz(_liste(_zeile(isbn=None, titel=lang[:50])), w) == (True, 0)
    assert platz(_liste(_zeile(isbn=None, titel=lang[:50], erscheinungsjahr=2001)), w) == (False, None)


@pytest.mark.parametrize("text", [
    _liste(_zeile(isbn="9783000000010")),  # dasselbe Werk, andere ISBN: vielleicht dieselbe Ausgabe
    _liste(_zeile(), _zeile()),
    "kein JSON", "[]", "{}",
])
def test_unklares_gibt_kein_beispiel(text):
    assert platz(text, _bestaetigt()) == (False, None)


def test_ohne_feste_ausgabe_kein_platz():
    assert platz(_liste(_zeile()), wahrheit(exemplar(), AUSGABE, [], [LESUNG])) == (False, None)


def test_aufteilung_fest_und_wachsend():
    schluessel = [f"werk:{i}" for i in range(2000)]
    wenig = {s for s in schluessel if im_pruefteil(s, 0.2)}
    mehr = {s for s in schluessel if im_pruefteil(s, 0.3)}
    assert wenig < mehr and 330 < len(wenig) < 470


def test_gleiches_werk_trotz_ausgabe_und_schreibweise():
    eine = wahrheit(exemplar(), AUSGABE, [], [LESUNG])
    andere = _bestaetigt(titel="Erfundene Garten (Taschenbuch)", autoren=["Erfunden, E."], isbn=None)
    assert eine.werk == andere.werk
