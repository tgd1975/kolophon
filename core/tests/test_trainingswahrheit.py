from datetime import UTC, datetime, timedelta

import pytest

from kolophon_core.trainingswahrheit import im_pruefteil, platz, stimmt, wahrheit

ZEIT = datetime(2030, 3, 4, tzinfo=UTC)
AUSGABE = {"ausgabe": "a1", "titel": "Der erfundene Garten: Roman", "autoren": ["Erika Erfunden"], "verlag": "Verlag",
           "auflage": None, "erscheinungsjahr": 1998, "isbn": "9783000000003", "quelle": "dnb"}
ZEICHEN = {"titel": 50, "autoren": 60, "sonst": 20}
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


def _liste(*zeilen, buch=None):
    import json
    return json.dumps({"buch": buch or LESUNG, "ausgaben": list(zeilen)})


def _zeile(**anders):
    felder = ("titel", "autoren", "verlag", "auflage", "erscheinungsjahr", "isbn")
    return {n: AUSGABE[n] for n in felder} | anders


def _bestaetigt(**anders):
    ausgabe = AUSGABE | anders
    return wahrheit(exemplar(), ausgabe, [korrektur("ausgabe", '"a1"')], [])


def test_platz_der_bestaetigten_ausgabe():
    fremd = _zeile(titel="Anderes", isbn="9783000000010")
    assert platz(_liste(fremd, _zeile()), _bestaetigt(), ZEICHEN) == (True, 1)
    assert platz(_liste(fremd), _bestaetigt(), ZEICHEN) == (True, None), "keine davon ist auch eine richtige Antwort"


def test_ohne_isbn_zaehlen_alle_angaben_auch_gekuerzt():
    lang = "Ein sehr langer erfundener Titel, der in der Liste abgeschnitten wird"
    w = _bestaetigt(isbn=None, titel=lang)
    gelesen = {"titel": lang, "autor": "Erfunden"}
    assert platz(_liste(_zeile(isbn=None, titel=lang[:50]), buch=gelesen), w, ZEICHEN) == (True, 0)
    assert platz(_liste(_zeile(isbn=None, titel=lang[:50], erscheinungsjahr=2001), buch=gelesen), w, ZEICHEN) == (False, None)


@pytest.mark.parametrize("text", [
    _liste(_zeile(isbn="9783000000010")),  # dasselbe Werk, andere ISBN: vielleicht dieselbe Ausgabe
    _liste(_zeile(), _zeile()),
    "kein JSON", "[]", "{}",
])
def test_unklares_gibt_kein_beispiel(text):
    assert platz(text, _bestaetigt(), ZEICHEN) == (False, None)


def test_ohne_feste_ausgabe_kein_platz():
    assert platz(_liste(_zeile()), wahrheit(exemplar(), AUSGABE, [], [LESUNG]), ZEICHEN) == (False, None)


def test_aufteilung_fest_und_wachsend():
    schluessel = [f"werk:{i}" for i in range(2000)]
    wenig = {s for s in schluessel if im_pruefteil(s, 0.2)}
    mehr = {s for s in schluessel if im_pruefteil(s, 0.3)}
    assert wenig < mehr and 330 < len(wenig) < 470


def test_gleiches_werk_trotz_ausgabe_und_schreibweise():
    eine = wahrheit(exemplar(), AUSGABE, [], [LESUNG])
    andere = _bestaetigt(titel="Erfundene Garten (Taschenbuch)", autoren=["Erfunden, E."], isbn=None)
    assert eine.werk == andere.werk


def test_ein_nie_bestaetigter_autor_steht_nicht_fest():
    """Ist nur der Titel berichtigt, kommt der Autor der eigenen Ausgabe aus der Lesung der KI."""
    hand = AUSGABE | {"ausgabe": "h", "quelle": "hand", "titel": "Der erfundene Garten"}
    nur_titel = [korrektur("titel", '"Der erfundene Garten"')]
    w = wahrheit(exemplar(), hand, nur_titel, [])
    assert (w.herkunft, w.autoren) == ("mensch", None)
    assert stimmt({"titel": "Der erfundene Garten", "autor": "Jemand"}, w), "über den Autor ist nichts bekannt"
    beides = wahrheit(exemplar(), hand, [*nur_titel, korrektur("autoren", '["Erika Erfunden"]', 1)], [])
    assert beides.autoren == ("Erika Erfunden",) and beides.werk == w.werk
    nach_wahl = wahrheit(exemplar(), hand, [korrektur("ausgabe", '"a1"', -1), *nur_titel], [])
    assert nach_wahl.autoren == ("Erika Erfunden",)


def test_ein_anderer_band_ist_ein_anderes_buch():
    w = _bestaetigt(titel="Die erfundene Reihe, Band 2")
    assert stimmt({"titel": "Die erfundene Reihe. Band 2", "autor": "Erfunden"}, w)
    assert stimmt({"titel": "Die erfundene Reihe", "autor": "Erfunden"}, w), "keine Nummer ist kein Widerspruch"
    assert stimmt({"titel": "Die erfundene Reihe. Band 3", "autor": "Erfunden"}, w) is False


def test_eine_frage_nach_einem_anderen_buch_lehrt_nichts():
    """Die KI las falsch, und die Liste passte zum Falschen: „keine davon“ wäre die falsche Lehre."""
    fremd = _zeile(titel="Anderes", isbn="9783000000010")
    assert platz(_liste(fremd, buch={"titel": "Anderes", "autor": "Erfunden"}), _bestaetigt(), ZEICHEN) == (False, None)


def test_gekuerzt_wird_nach_der_grenze_der_angabe():
    w = _bestaetigt(isbn=None, verlag="Verlag mit einem sehr langen Namen")
    passt = _zeile(isbn=None, verlag="Verlag mit einem sehr langen Namen"[:20])
    assert platz(_liste(passt), w, ZEICHEN) == (True, 0)
    # Kürzer als die Grenze ist nicht gekürzt, sondern ein anderer Verlag
    assert platz(_liste(passt | {"verlag": "Verlag"}), w, ZEICHEN) == (False, None)


@pytest.mark.parametrize("gelesen, urteil", [
    ("Erfundener Führer: Wien", True), ("Erfundener Führer", True), ("Erfundener Führer: Wien, mit Stadtplan", None),
    ("Erfundener Führer: Graz", None), ("Ein anderer Führer: Wien", False)])
def test_ein_abweichender_untertitel_ist_unklar(gelesen, urteil):
    w = _bestaetigt(titel="Erfundener Führer: Wien")
    assert stimmt({"titel": gelesen, "autor": "Erfunden"}, w) is urteil


@pytest.mark.parametrize("gelesen, urteil", [
    ("Erfundener Führer: Graz", True), ("Erfundener Führer", None), ("Erfundener Führer: Wien", False)])
def test_was_jemand_berichtigt_hat_gilt_nicht_mehr_als_richtig(gelesen, urteil):
    titel = "Erfundener Führer: Graz"
    w = wahrheit(exemplar(), AUSGABE | {"ausgabe": "h", "quelle": "hand", "titel": titel}, [korrektur("titel", '"x"')], [])
    assert stimmt({"titel": gelesen, "autor": None}, w) is urteil


def test_ein_katalogtreffer_mit_anderem_untertitel_bestaetigt_nichts():
    lesung = {"titel": "Erfundener Führer: Wien", "autor": "Erfunden"}
    ausgabe = AUSGABE | {"titel": "Erfundener Führer: Graz"}
    assert wahrheit(exemplar(), ausgabe, [], [lesung]) is None


def test_eine_spaetere_bestaetigung_loest_die_berichtigung_ab():
    k = [korrektur("titel", '"Alt"'), korrektur("ausgabe", '"a1"', 1)]
    w = wahrheit(exemplar(), AUSGABE, k, [])
    assert (w.herkunft, w.ausgabe, w.woertlich) == ("mensch", AUSGABE, False)


def test_eine_freigabe_ist_eine_eigene_herkunft():
    frei = [korrektur("ausgabe", '"a1"')]
    w = wahrheit(exemplar(), AUSGABE, frei, [], {"e0"})
    assert (w.herkunft, w.ausgabe) == ("freigabe", None), "welche Ausgabe, hat vielleicht niemand angesehen"
    assert wahrheit(exemplar(isbn_gescannt=AUSGABE["isbn"]), AUSGABE, frei, [], {"e0"}).herkunft == "scan"
    titel = wahrheit(exemplar(), AUSGABE | {"quelle": "hand"}, [*frei, korrektur("titel", '"x"', 1)], [], {"e0"})
    assert (titel.herkunft, titel.autoren) == ("mensch", None)


@pytest.mark.parametrize("alt, neu", [
    ("Die Mutter", "Die Mütter"), ("Der Leiter", "Die Leiter"), ("Schon", "Schön"), ("La cote", "La côté"),
    ("Die Chronik, Band 1", "Die Chronik, Band 2"), ("Faust. Erster Teil", "Faust. Zweiter Teil")])
def test_die_verworfene_lesung_ist_falsch_auch_bei_einem_einzigen_zeichen(alt, neu):
    w = wahrheit(exemplar(), AUSGABE | {"ausgabe": "h", "quelle": "hand", "titel": neu}, [korrektur("titel", '"x"')], [])
    assert stimmt({"titel": alt, "autor": None}, w) is False
    assert stimmt({"titel": neu.upper(), "autor": None}, w) is True, "am Rücken steht oft alles groß"
    # Ist nur die Ausgabe bestätigt, ist ein anderer Umlaut ein Lesefehler, kein anderes Buch
    assert stimmt({"titel": alt, "autor": None}, _bestaetigt(titel=neu)) is not True


@pytest.mark.parametrize("lesung, urteil", [
    ({"titel": "Der erfundene Garten", "autor": "Erika Erfunden"}, True),
    ({"titel": "Der erfundene Garten", "autor": "E. Erfunden"}, True),
    ({"titel": "Der erfundene Garten", "autor": None}, True),
    ({"titel": "Der erfundene Garten", "autor": "Hans Erfunden; Niemand Dazu"}, None),
    ({"titel": "Der erfundene Garten", "autor": "Erik Erfunden"}, None),
    ({"titel": "Der erfundene Garten (Band 7)", "autor": "Erfunden"}, None),
    ({"titel": "Der erfundene Garten: Frei erfunden", "autor": "Erfunden"}, None),
    ({"titel": "Der erfundene Garten", "autor": "Jemand"}, False),
])
def test_richtig_gelesen_heisst_jedes_wort_ist_belegt(lesung, urteil):
    assert stimmt(lesung, _bestaetigt()) is urteil


def test_eine_ausgabe_ohne_autor_macht_die_lesung_nicht_falsch():
    w = _bestaetigt(autoren=[])
    assert stimmt({"titel": "Der erfundene Garten", "autor": "Erfunden"}, w) is None
    assert stimmt({"titel": "Der erfundene Garten", "autor": None}, w) is True


def test_am_ruecken_darf_mehr_untertitel_stehen_als_im_katalog():
    kurz = AUSGABE | {"titel": "Der erfundene Garten"}
    lesung = {"titel": "Der erfundene Garten: Roman aus dem Süden", "autor": "Erfunden"}
    w = wahrheit(exemplar(), kurz, [], [lesung])
    assert (w.herkunft, stimmt(lesung, w)) == ("katalog", None)


@pytest.mark.parametrize("gelesen", [
    {"titel": "Der erfundene Garten: Roman aus dem Süden", "autor": "Hans Erfunden"},
    {"titel": "Die Mauer und der erfundene Garten", "autor": "Erfunden"}])
def test_mehr_am_ruecken_bestaetigt_nur_dasselbe_buch_desselben_autors(gelesen):
    assert wahrheit(exemplar(), AUSGABE | {"titel": "Der erfundene Garten"}, [], [gelesen]) is None


def test_ein_uebersprungenes_wort_ist_kein_fehler():
    w = _bestaetigt(titel="Der erfundene Garten: Roman. Band 2")
    assert stimmt({"titel": "Der erfundene Garten. Band 2", "autor": "Erfunden"}, w) is True


def test_ein_scan_ohne_katalog_bestaetigt_nur_die_nummer():
    e = exemplar(isbn_gescannt=AUSGABE["isbn"])
    for quelle in ("lesung", "hand"):
        assert wahrheit(e, AUSGABE | {"quelle": quelle}, [], [LESUNG]) is None


def test_eine_spaetere_freigabe_stuft_nichts_herab():
    einzeln, frei = korrektur("ausgabe", '"a1"'), korrektur("ausgabe", '"a1"', 2)
    w = wahrheit(exemplar(), AUSGABE, [einzeln, frei], [], {"e2"})
    assert (w.herkunft, w.ausgabe) == ("mensch", AUSGABE)
    hand = AUSGABE | {"ausgabe": "h", "quelle": "hand"}
    k = [korrektur("titel", '"x"'), korrektur("ausgabe", '"h"', 2)]
    w = wahrheit(exemplar(), hand, k, [], {"e2"})
    assert (w.herkunft, w.woertlich, w.autoren) == ("mensch", True, None)
    nur_verlag = [korrektur("verlag", '"x"'), korrektur("ausgabe", '"h"', 2)]
    assert wahrheit(exemplar(), hand, nur_verlag, [], {"e2"}).herkunft == "freigabe"


@pytest.mark.parametrize("feld, wert", [
    ("autoren", ["Otto Zweiter"]), ("autoren", ["Erika Erfunden", "Otto Zweiter"]), ("verlag", "Anderer"), ("auflage", "2. Auflage"), ("erscheinungsjahr", 2001)])
def test_ohne_isbn_zaehlt_jede_angabe(feld, wert):
    w = _bestaetigt(isbn=None)
    assert platz(_liste(_zeile(isbn=None)), w, ZEICHEN) == (True, 0)
    assert platz(_liste(_zeile(isbn=None, **{feld: wert})), w, ZEICHEN) == (False, None)


def test_ein_abgeschnittenes_wort_ist_nicht_gelesen():
    w = _bestaetigt(titel="Erfundener Führer: Wiener Neustadt")
    urteil = lambda titel: stimmt({"titel": titel, "autor": "Erfunden"}, w)
    assert urteil("Erfundener Führer: Wien") is None
    assert urteil("Erfundener Führer: Wiener Neustadt") is urteil("Erfundener Führer: WienerNeustadt") is True


def test_vor_und_nachname_gehoeren_zum_selben_autor():
    w = _bestaetigt(autoren=["Erika Erfunden", "Otto Zweiter"])
    urteil = lambda autor: stimmt({"titel": "Der erfundene Garten", "autor": autor}, w)
    assert urteil("Erika Erfunden; O. Zweiter") is urteil("Zweiter") is True
    assert urteil("Otto Erfunden") is None


def test_eine_freigabe_bestaetigt_nicht_einzeln_was_davor_ein_anderer_wert_war():
    k = [korrektur("ausgabe", '"a0"'), korrektur("ausgabe", '"a1"', 2)]
    w = wahrheit(exemplar(), AUSGABE, k, [], {"e2"})
    assert (w.herkunft, w.ausgabe) == ("freigabe", None)


def test_nach_einer_berichtigung_steht_die_bestaetigte_ausgabe_nicht_mehr_fest():
    k = [korrektur("ausgabe", '"a1"'), korrektur("verlag", '"Anderer"', 1)]
    w = wahrheit(exemplar(), AUSGABE | {"ausgabe": "h", "quelle": "hand", "verlag": "Anderer"}, k, [])
    assert (w.herkunft, w.autoren, w.ausgabe) == ("mensch", ("Erika Erfunden",), None)
