"""Titel oder Autor von Hand berichtigt: Von der falschen Ausgabe bleibt nichts stehen."""
import json

import pytest

import nachgestellt
from hilfen import lege_buch_ab, seite, seitenbild
from kolophon_pipeline import ids
from kolophon_pipeline.kataloge.openlibrary import OpenLibrary

# Was die nachgestellte Ausgabe über Titel und Autor hinaus nennt
AUS_DEM_KATALOG = {
    "isbn": None, "verlag": "Erfundener Verlag", "erscheinungsjahr": 1998, "auflage": "4. Auflage",
    "reihe": "Erfundene Reihe", "band": "3", "uebersetzer": ["Uta Übertrag"],
    "originaltitel": "Made Up", "originalsprache": "en", "themen": ["Erfundenes"],
    "orte": ["Nirgendheim"],
}
GELEERT = {
    "isbn": None, "erscheinungsjahr": None, "auflage": None, "reihe": None, "band": None,
    "uebersetzer": [], "originaltitel": None, "originalsprache": None, "themen": [], "orte": [],
}
RUECKENVERLAG = "Verlag vom Rücken"
ANDERE = "9783161484100"
FREMD = nachgestellt.isbn_zu("Kennt kein Katalog")
VORHER, DANN, NACHHER = "2026-11-02T09:00:00Z", "2026-11-02T10:00:00Z", "2026-11-02T11:00:00Z"


@pytest.fixture
def ziel(welt, monkeypatch):
    """Ein Buch aus dem Regal mit gewählter Ausgabe, die viel mehr nennt als der Rücken."""
    original = OpenLibrary.lies
    mehr = {n: w for n, w in AUS_DEM_KATALOG.items() if n != "isbn"}
    monkeypatch.setattr(OpenLibrary, "lies", lambda self, antwort: [
        satz | mehr for satz in original(self, antwort)])
    for sha, lesung in welt.modell.ruecken.items():
        welt.modell.ruecken[sha] = lesung | {"verlag": RUECKENVERLAG}
    welt.lege_ab()
    welt.lauf()
    e = min((e for e in welt.zeilen("exemplare") if e["gelesen_titel"] and e["ausgabe"]),
            key=lambda e: (e["gelesen_titel"], e["exemplar"]))
    assert _ausgabe(welt, e["exemplar"])["isbn"] == _katalog_isbn(e)
    return e


def _katalog_isbn(ziel) -> str:
    return nachgestellt.isbn_zu(ziel["gelesen_titel"])


def _exemplar(welt, kennung):
    return next(e for e in welt.zeilen("exemplare") if e["exemplar"] == kennung)


def _ausgabe(welt, exemplar) -> dict:
    kennung = _exemplar(welt, exemplar)["ausgabe"]
    return next(a for a in welt.zeilen("ausgaben") if a["ausgabe"] == kennung)


def _letzte(welt, tabelle, art, kennung):
    zeilen = [z for z in welt.zeilen(tabelle) if (z["art"], z["kennung"]) == (art, kennung)]
    return json.loads(max(zeilen, key=lambda z: z["nummer"])["daten"])


def _verkauf(welt, exemplar):
    return next(z for z in welt.zeilen("verkauf") if z["exemplar"] == exemplar)


def _korrigiere(welt, ziel, feld, wert, zeit=DANN):
    welt.ereignis("angabe_korrigiert", {"exemplar": ziel["exemplar"], "feld": feld, "wert": wert},
                  zeit=zeit)


def _scanne(welt, ziel, isbn, zeit):
    welt.ereignis("isbn_gescannt", {"exemplar": ziel["exemplar"], "isbn": isbn}, zeit=zeit)


@pytest.mark.parametrize("feld, wert", [
    ("titel", "Richtiger Titel"), ("autoren", ["Richtige Autorin"])])
def test_nichts_unbestaetigtes_aus_der_gewaehlten_ausgabe(welt, ziel, feld, wert):
    gefragt = len(welt.modell.aufrufe)
    _korrigiere(welt, ziel, feld, wert)
    welt.lauf()

    x = ziel["exemplar"]
    hand = _ausgabe(welt, x)
    assert (hand["quelle"], hand[feld]) == ("hand", wert)
    assert {n: hand[n] for n in GELEERT} == GELEERT
    # Vom Rücken gelesen, nicht aus dem Katalog
    assert (hand["verlag"], hand["sprache"]) == (RUECKENVERLAG, ziel["gelesen_sprache"])
    if feld == "titel":
        assert hand["autoren"] == [ziel["gelesen_autor"]]
    else:
        assert hand["titel"] == ziel["gelesen_titel"]

    # Und auf keinem anderen Weg: Apps, Verkauf, Einordnung
    assert _letzte(welt, "aenderungen", "ausgabe", hand["ausgabe"])["isbn"] is None
    meldung = _letzte(welt, "rueckmeldungen", "buch", x)
    assert (meldung["ausgabe"]["isbn"], meldung["verlag"], meldung["vorschlaege"]) == (
        None, RUECKENVERLAG, [])
    assert (_verkauf(welt, x)["isbn"], _verkauf(welt, x)["isbn_aus_scan"]) == (None, False)
    (frage,) = [a.text for a in welt.modell.aufrufe[gefragt:] if a.aufgabe == "buch_einordnen"]
    assert not any(w in frage for w in (
        "Erfundener Verlag", "1998", "Erfundene Reihe", "Uta Übertrag", "Made Up", "Erfundenes"))


def test_was_auf_den_seiten_des_buchs_steht_bleibt(welt):
    titel = "Die Schule der Nebel"
    welt.kataloge.buecher[titel] = {"titel": titel, "autor": "Erna Erfunden", "sprache": "de"}
    isbn = nachgestellt.isbn_zu(titel)
    lege_buch_ab(welt, [("impressum", seitenbild("impressum"), seite(
        titel=titel, auflage="2. Auflage", isbn_text=isbn, sprache="de"))])
    welt.lauf()
    (e,) = welt.zeilen("exemplare")
    assert _ausgabe(welt, e["exemplar"])["erscheinungsjahr"] == 1998
    _korrigiere(welt, e, "titel", "Richtiger Titel")
    welt.lauf()
    hand = _ausgabe(welt, e["exemplar"])
    # Die ISBN aus dem Impressum ist gelesen, kein Scan: Jahr und Verlag des Katalogs fallen weg
    assert (hand["isbn"], hand["auflage"], hand["erscheinungsjahr"], hand["verlag"]) == (
        isbn, "2. Auflage", None, None)


def test_ein_scan_der_alten_isbn_trifft_das_berichtigte_buch_nicht(welt, ziel):
    _korrigiere(welt, ziel, "titel", "Richtiger Titel")
    welt.lauf()
    welt.ereignis("isbn_gescannt", {
        "isbn": _katalog_isbn(ziel), "standort": {"raum": None, "kasten": "K01", "boden": None}},
        zeit=NACHHER)
    welt.lauf()
    x = ziel["exemplar"]
    assert _exemplar(welt, x)["isbn_gescannt"] is None
    assert x not in {z["exemplar"] for z in welt.zeilen("isbn_listen")}
    (neu,) = [e for e in welt.zeilen("exemplare") if e["isbn_gescannt"] == _katalog_isbn(ziel)]
    assert neu["exemplar"] != x


@pytest.mark.parametrize("zeit", [VORHER, NACHHER])
@pytest.mark.parametrize("gleich", [True, False])
def test_ein_scan_mit_anderer_isbn_bleibt(welt, ziel, zeit, gleich):
    """`gleich`: Scan und Korrektur kommen im selben Lauf an."""
    schritte = [lambda: _scanne(welt, ziel, FREMD, zeit),
                lambda: _korrigiere(welt, ziel, "titel", "Richtiger Titel")]
    for schritt in schritte if zeit == VORHER else reversed(schritte):
        schritt()
        if not gleich:
            welt.lauf()
    welt.lauf()

    x = ziel["exemplar"]
    hand = _ausgabe(welt, x)
    assert (hand["quelle"], hand["isbn"]) == ("hand", FREMD)
    assert _exemplar(welt, x)["isbn_gescannt"] == FREMD
    assert {n: hand[n] for n in GELEERT if n != "isbn"} == {
        n: w for n, w in GELEERT.items() if n != "isbn"}
    assert (_verkauf(welt, x)["isbn"], _verkauf(welt, x)["isbn_aus_scan"]) == (FREMD, True)


@pytest.mark.parametrize("zeit", [VORHER, NACHHER])
def test_von_hand_eingegebenes_bleibt(welt, ziel, zeit):
    for feld, wert in (("verlag", "Handverlag"), ("erscheinungsjahr", 1977), ("reihe", "Handreihe"),
                       ("isbn", FREMD)):
        _korrigiere(welt, ziel, feld, wert, zeit)
    welt.lauf()
    _korrigiere(welt, ziel, "titel", "Richtiger Titel")
    welt.lauf()
    hand = _ausgabe(welt, ziel["exemplar"])
    assert (hand["titel"], hand["verlag"], hand["erscheinungsjahr"], hand["reihe"], hand["isbn"]) == (
        "Richtiger Titel", "Handverlag", 1977, "Handreihe", FREMD)
    assert (hand["band"], hand["auflage"], hand["originaltitel"]) == (None, None, None)


def test_die_isbn_von_hand_bleibt_auch_nach_einem_spaeteren_scan(welt, ziel):
    _korrigiere(welt, ziel, "isbn", ANDERE, VORHER)
    _korrigiere(welt, ziel, "titel", "Richtiger Titel")
    _scanne(welt, ziel, FREMD, NACHHER)
    welt.lauf()
    assert _ausgabe(welt, ziel["exemplar"])["isbn"] == ANDERE


def test_ein_von_hand_geleerter_scan_rettet_die_ausgabe_nicht(welt, ziel):
    _scanne(welt, ziel, _katalog_isbn(ziel), VORHER)
    _korrigiere(welt, ziel, "isbn", None)
    _korrigiere(welt, ziel, "titel", "Richtiger Titel", NACHHER)
    welt.lauf()
    hand = _ausgabe(welt, ziel["exemplar"])
    assert {n: hand[n] for n in GELEERT} == GELEERT


@pytest.mark.parametrize("zeit", [VORHER, NACHHER])
def test_passt_die_ausgabe_zum_scan_bleibt_sie(welt, ziel, zeit):
    _scanne(welt, ziel, _katalog_isbn(ziel), zeit)
    _korrigiere(welt, ziel, "titel", "Richtiger Titel")
    welt.lauf()
    hand = _ausgabe(welt, ziel["exemplar"])
    soll = AUS_DEM_KATALOG | {"isbn": _katalog_isbn(ziel)}
    assert (hand["titel"], {n: hand[n] for n in soll}) == ("Richtiger Titel", soll)


@pytest.mark.parametrize("art", ["ausgabe_bestaetigt", "freigegeben"])
def test_eine_bestaetigte_ausgabe_bleibt_auch_nach_der_korrektur(welt, ziel, art):
    x, gewaehlt = ziel["exemplar"], ziel["ausgabe"]
    daten = {"exemplar": x, "ausgabe": gewaehlt} if art == "ausgabe_bestaetigt" else {
        "kasten": "K01", "boden": None, "exemplare": [{"exemplar": x, "ausgabe": gewaehlt}]}
    welt.ereignis(art, daten, zeit=VORHER)
    welt.lauf()
    _korrigiere(welt, ziel, "titel", "Richtiger Titel")
    welt.lauf()
    hand = _ausgabe(welt, x)
    soll = AUS_DEM_KATALOG | {"isbn": _katalog_isbn(ziel)}
    assert (hand["titel"], {n: hand[n] for n in soll}) == ("Richtiger Titel", soll)


def test_ein_anderes_feld_laesst_die_gewaehlte_ausgabe(welt, ziel):
    _korrigiere(welt, ziel, "erscheinungsjahr", 1977)
    welt.lauf()
    hand = _ausgabe(welt, ziel["exemplar"])
    soll = AUS_DEM_KATALOG | {"isbn": _katalog_isbn(ziel), "erscheinungsjahr": 1977}
    assert (hand["quelle"], {n: hand[n] for n in soll}) == ("hand", soll)
    assert _verkauf(welt, ziel["exemplar"])["isbn"] == _katalog_isbn(ziel)


def test_ein_anderes_feld_aendert_auch_neben_einem_fremden_scan_nur_sich(welt, ziel):
    _scanne(welt, ziel, FREMD, VORHER)
    _korrigiere(welt, ziel, "erscheinungsjahr", 1977)
    welt.lauf()
    assert _ausgabe(welt, ziel["exemplar"])["isbn"] == _katalog_isbn(ziel)


@pytest.mark.parametrize("scan", [None, FREMD])
def test_ein_zweiter_lauf_aendert_nichts(welt, ziel, scan):
    if scan:
        _scanne(welt, ziel, scan, VORHER)
    _korrigiere(welt, ziel, "titel", "Richtiger Titel")
    welt.lauf()
    stand = welt.abzug()
    welt.lauf()
    assert welt.abzug() == stand


def test_eine_frueher_berechnete_ausgabe_von_hand_wird_neu_berechnet(welt, ziel):
    x = ziel["exemplar"]
    alt = _ausgabe(welt, x) | {
        "ausgabe": ids.kennung("ausgabe", "hand", x), "quelle": "hand", "katalognummer": None,
        "titel": "Richtiger Titel"}
    welt.speicher.einfuegen(welt.sammlung, "ausgaben", [alt])
    _korrigiere(welt, ziel, "titel", "Richtiger Titel")
    welt.lauf()
    hand = _ausgabe(welt, x)
    assert hand["ausgabe"] == alt["ausgabe"]
    assert {n: hand[n] for n in GELEERT} == GELEERT
