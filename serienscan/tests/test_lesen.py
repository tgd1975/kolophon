"""Strichcode und gedruckte ISBN in einem Bild. Was über mehrere Bilder gilt: test_leser.py."""
import random

import numpy as np
import pytest

import bilder
from bilder import ANDERE, ISBN, ROT
from nachgestellt import TEXT, TEXT_ANDERE, Texterkennung
from kolophon_serienscan import strichcode
from kolophon_serienscan.aufdruck import Textleser, halbe_isbn, isbns_im_text, rapidocr
from kolophon_serienscan.strichcode import Strichcodeleser


def gelesen(bild):
    return Strichcodeleser().lies(bilder.grau_rot(bild)).isbns


@pytest.mark.parametrize("bild", [
    bilder.mittig(bilder.strichcode()),
    bilder.kamerabild((bilder.strichcode(), 10, 10)),
    bilder.kamerabild((bilder.strichcode(), 1920 - 480 - 5, 1080 - 320 - 5)),
    bilder.mittig(bilder.gedreht(bilder.strichcode(), 17)),
    bilder.mittig(bilder.gedreht(bilder.strichcode(), 90)),
    bilder.mittig(bilder.gedreht(bilder.strichcode(), 180)),
    bilder.mittig(bilder.strichcode(grund=ROT)),
], ids=["mitte", "ecke", "gegenueber", "schraeg", "quer", "kopfueber", "auf_rot"])
def test_strichcode_wird_ueberall_gelesen(bild):
    assert gelesen(bild) == {ISBN}


def test_zwei_verschiedene_strichcodes_werden_beide_gemeldet():
    zwei = bilder.kamerabild((bilder.strichcode(ISBN), 100, 100), (bilder.strichcode(ANDERE), 1000, 600))
    assert gelesen(zwei) == {ISBN, ANDERE}


def test_ein_anderer_strichcode_zaehlt_nicht():
    assert gelesen(bilder.mittig(bilder.strichcode("4006381333931"))) == set()  # kein Buch


def test_gemeldet_wird_nur_eine_isbn_mit_richtiger_pruefziffer(monkeypatch):
    """Was ein Leser sonst noch liefert, Preiscode oder Verlesenes, zählt nicht."""

    class Code:
        def __init__(self, text):
            self.text = text

    falsch = [Code("9783000000004"), Code("4006381333931")]
    monkeypatch.setattr(strichcode.zxingcpp, "read_barcodes", lambda *a, **k: [*falsch, Code(ISBN)])
    assert gelesen(bilder.kamerabild()) == {ISBN}


@pytest.mark.parametrize("zeilen,erwartet", [
    (["ISBN 978-3-00-000000-3"], {ISBN}),
    (["ISBN 3-00-000000-3"], {ISBN}),
    (["ISBN 3-00-000000-0"], set()),
    (["978 3 000 00000 3", "Preis 12,80"], {ISBN}),
    (["9 7 8 - 3 - 0 0 - 0 0 0 0 0 0 - 3"], {ISBN}),
    (["ISBN 978-3-00-000000-4"], set()),
    (["Auflage 12345678901234"], set()),
    (["ISBN 978-3-00-000000-3", "ISBN 978-3-00-000001-0"], {ISBN, ANDERE}),
])
def test_isbn_im_text(zeilen, erwartet):
    assert isbns_im_text(zeilen) == erwartet


@pytest.mark.parametrize("zeile", ["ISBN3-00-I00000-7", "3-00-l00000-7", "ISBN 978-3-00-|00000-2"])
def test_eine_alte_eins_sieht_aus_wie_ein_i(zeile):
    assert isbns_im_text([zeile]) == {"9783001000002"}


@pytest.mark.parametrize("zeile", ["1sBN 3-00-0000S0-X", "ISBN 3-oo-0ooo50-X", "3-00-0000So-X"])
def test_alte_ziffern_sehen_aus_wie_buchstaben(zeile):
    assert isbns_im_text([zeile]) == {"9783000000508"}


@pytest.mark.parametrize("zeile,erwartet", [
    ("ISBNzur3000000003", {ISBN}), ("ISBN  ab  3-00-000000-3", {ISBN}),
    ("ISBN siehe Seite 3000000003", set()), ("ISBNzur3000000004", set()),
])
def test_ein_wenig_fremdes_zwischen_isbn_und_nummer_stoert_nicht(zeile, erwartet):
    """Unter einem Preisaufkleber scheint der alte Aufdruck durch."""
    assert isbns_im_text([zeile]) == erwartet


@pytest.mark.parametrize("zeile", ["3-00-000000-3", " 3-00-000000-3 ", "3–00–000000–3"])
def test_zehnstellig_ohne_isbn_zaehlt_allein_in_der_zeile(zeile):
    """Auf älteren Umschlägen steht nur die Nummer."""
    assert isbns_im_text(["Ein Verlag", zeile]) == {ISBN}


def test_zehnstellig_ohne_isbn_auch_mit_x():
    assert isbns_im_text(["3-00-000002-X"]) == {"9783000000027"}


def test_eine_telefonnummer_unter_dem_wort_isbn_zaehlt_nicht():
    assert isbns_im_text(["ISBN", "Tel. 3-00-000000-3"]) == set()
    assert isbns_im_text(["ISBN", "3 00 000000 3"]) == {ISBN}  # die Nummer selbst darf darunter stehen


@pytest.mark.parametrize("zeile", [
    "Tel. 3-00-000000-3", "3-00-000000-3 DM 20", "3000000003", "3 00 000000 3", "3-00-000000-4",
    "3-00000000-3", "3-00-00-0000-3", "03-00-000000-3",
])
def test_sonst_zaehlt_zehnstellig_nur_mit_isbn_davor(zeile):
    assert isbns_im_text([zeile]) == set()


@pytest.mark.parametrize("zeile", ["19783000000003", "97830000000031"])
def test_dreizehn_ziffern_in_einer_laengeren_zahl_sind_keine_isbn(zeile):
    assert isbns_im_text([zeile]) == set()


# Die ersten zehn Ziffern dieser erfundenen Nummer sind für sich eine gültige ISBN-10
TAEUSCHEND = "9783000004001"


@pytest.mark.parametrize("zeile", [
    "978-3-000004-00-1", "ISBN 978-3-000004-00-1", "ISBN978-3-000004-00-1", "ISBN 978 3 000004 00 1",
    "ISBN-13: 978-3-000004-00-1", "ISBN: 978–3–000004–00–1",
])
def test_in_der_dreizehnstelligen_steckt_keine_zweite(zeile):
    assert isbns_im_text([zeile]) == {TAEUSCHEND}


@pytest.mark.parametrize("zeile", ["ISBN 978-3-000004-00-2", "978-3-000004-00-2", "ISBN 978-3-000004-0?-1"])
def test_auch_aus_einer_falsch_gelesenen_dreizehnstelligen_wird_keine_zehnstellige(zeile):
    assert isbns_im_text([zeile]) == set()


@pytest.mark.parametrize("zeile", [
    "ISBN 978-3-00000-4", "ISBN978-3-00000-4", "ISBN 978 3 00000 4", "ISBN: 9783000004", "978-3-00000-4",
    " 978–3–00000–4 ",
])
def test_eine_nach_zehn_ziffern_abgeschnittene_ist_keine_zehnstellige(zeile):
    """Die Zeile bricht dort ab, wo die ersten zehn Ziffern zufällig eine gültige Prüfziffer haben."""
    assert isbns_im_text(["Ein Verlag", zeile]) == set()
    assert halbe_isbn(["Ein Verlag", zeile])  # da wird weitergelesen


def test_eine_andere_nummer_allein_in_der_zeile_ist_keine_halbe():
    """Sonst schöbe jede Bestellnummer das Zählen auf."""
    assert not halbe_isbn(["Ein Verlag", "3-00-000000-4"])


def test_die_abgeschnittene_gilt_auch_beim_lesen_nicht():
    assert lese(["978-3-00000-4"], ["978-3-00000-4"]).isbn is None


def test_eine_zehnstellige_mit_preis_dahinter_zaehlt_weiter():
    assert isbns_im_text(["ISBN 3-00-000000-3 2 Euro"]) == {ISBN}


def test_jede_dreizehnstellige_ergibt_genau_eine_isbn():
    """Viele erfundene Nummern, gegliedert wie üblich: Präfix, Gruppe, Verlag, Titel, Prüfziffer."""
    zufall = random.Random(55)
    falsch = []
    for _ in range(3000):
        praefix, gruppe = zufall.choice([("978", "0"), ("978", "1"), ("978", "2"), ("978", "3"), ("979", "10")])
        verlag = zufall.randint(2, 9 - len(gruppe) - 1)
        rumpf = "".join(zufall.choice("0123456789") for _ in range(9))[:9 - len(gruppe)]
        zwoelf = praefix + gruppe + rumpf
        pruef = str(-sum(int(z) * (3 if i % 2 else 1) for i, z in enumerate(zwoelf)) % 10)
        t = zufall.choice(["-", " ", "–"])
        gedruckt = t.join([praefix, gruppe, rumpf[:verlag], rumpf[verlag:], pruef])
        for zeile in (gedruckt, f"ISBN {gedruckt}", f"ISBN{gedruckt}"):
            if isbns_im_text([zeile]) != {zwoelf + pruef}:
                falsch.append(zeile)
    assert falsch == []


LEER = np.zeros((1080, 1920), np.uint8)


def lese(*lesungen, gleiche=2, leere=2, versuche=3):
    leser = Textleser(Texterkennung(*lesungen), gleiche, leere, versuche)
    for _ in lesungen:
        leser.lese(LEER)
    return leser


def test_gedruckt_zaehlt_erst_nach_zwei_gleichen_lesungen():
    assert lese([TEXT]).isbn is None
    assert lese([TEXT], [TEXT]).isbn == ISBN
    assert lese([TEXT], [TEXT_ANDERE]).isbn is None
    assert lese([TEXT], [TEXT], [TEXT_ANDERE]).isbn is None


def test_zwei_verschiedene_im_text_bleiben_offen():
    leser = lese([TEXT], [TEXT, TEXT_ANDERE], [TEXT])
    assert (leser.isbn, leser.zwei) == (None, False)
    assert lese([TEXT, TEXT_ANDERE]).zwei


def test_nach_zwei_leeren_lesungen_ist_das_buch_weg():
    assert lese([TEXT], [TEXT], []).isbn == ISBN
    assert lese([TEXT], [TEXT], [], []).isbn is None


def test_erst_nach_der_bestaetigung_genuegt_die_zeile():
    """Bestätigt wird am ganzen Bild. Danach liegt der Ausschnitt um die Zeile, und seine Koordinaten
    gelten wieder im ganzen Bild."""
    ausschnitte = []

    def ocr(bild):
        ausschnitte.append(bild.shape)
        links, oben = (300, 500) if len(ausschnitte) <= 2 else (100, 100)
        ecken = [[links, oben], [links + 400, oben], [links + 400, oben + 40], [links, oben + 40]]
        return [(ecken, TEXT)]

    leser = Textleser(ocr, gleiche=2, leere=2, versuche=3)
    leser.lese(LEER)
    leser.lese(LEER)
    ort = leser._ort
    leser.lese(LEER)
    assert ausschnitte[1] == LEER.shape and leser.isbn == ISBN
    assert ausschnitte[2][0] < 400 and leser._ort == ort


def test_nach_zwei_nummern_wird_wieder_das_ganze_bild_gelesen():
    ocr = Texterkennung([TEXT, TEXT_ANDERE])
    leser = Textleser(ocr, gleiche=2, leere=2, versuche=3)
    leser.lese(LEER)
    leser.lese(LEER)
    assert [b.shape for b in ocr.bilder] == [(1080, 1920)] * 2


def test_die_zweite_isbn_der_seite_wird_nicht_ueberlesen():
    """Originalausgabe und Taschenbuch: Sieht die erste Lesung nur eine, bestätigt das ganze Bild."""
    ocr = Texterkennung([TEXT], [TEXT, TEXT_ANDERE], [TEXT])
    leser = Textleser(ocr, gleiche=2, leere=2, versuche=3)
    for n in range(3):
        leser.lese(LEER)
        assert leser.isbn is None and leser.zwei == (n == 1)
    assert [b.shape for b in ocr.bilder] == [LEER.shape] * 3


HALB = "ISBN 3-00-00?001-O"  # die zweite Nummer unter einem Aufkleber


@pytest.mark.parametrize("zeilen", [
    [HALB], ["ISBN 978-3-00-000001-1"], ["ISBN-13: 978-3-00-0?0001-0"],
])
def test_eine_halb_gelesene_isbn_daneben_haelt_zunaechst_alles_offen(zeilen):
    leser = lese(*[[TEXT, *zeilen]] * 3)
    assert (leser.isbn, leser.zwei, leser.leerlauf) == (None, False, 3)
    assert leser.befund.isbn and leser.befund.kennzeichen is None


def test_eine_halb_gelesene_isbn_sperrt_nur_einige_lesungen_lang():
    """Manche zweite Nummer ist falsch gedruckt und wird nie gültig."""
    seite = [TEXT, "ISBN 978-3-00-000001-1"]
    assert lese(*[seite] * 4).isbn is None  # drei gesperrt, dann erst eine gezählte Lesung
    assert lese(*[seite] * 5).isbn == ISBN
    assert lese(*[seite] * 5, versuche=5).isbn is None


def test_zwei_gueltige_sperren_ohne_ende():
    leser = lese(*[[TEXT, TEXT_ANDERE]] * 40)
    assert leser.isbn is None and leser.zwei
    gemischt = [[TEXT, HALB]] * 5 + [[TEXT, TEXT_ANDERE]] * 40
    assert lese(*gemischt).isbn is None


def test_ein_neues_bild_wird_wieder_aufgeschoben():
    leser = lese(*[[TEXT, HALB]] * 5)
    leser.neues_bild()
    leser.vergiss()
    leser._ocr = Texterkennung(*[[TEXT, HALB]] * 3)
    for _ in range(3):
        leser.lese(LEER)
    assert leser.isbn is None


def test_nach_einer_halben_isbn_wird_neu_gezaehlt():
    assert lese([TEXT], [HALB], [TEXT]).isbn is None
    assert lese([TEXT], [TEXT, HALB], [TEXT]).isbn is None
    assert lese([TEXT], [HALB], [TEXT], [TEXT]).isbn == ISBN


def test_was_schon_bestaetigt_ist_bleibt_dabei_bestaetigt():
    """Sonst zählte ein liegendes Buch nach ein paar wackligen Lesungen noch einmal."""
    assert lese([TEXT], [TEXT], [TEXT, HALB], [TEXT, HALB]).isbn == ISBN


@pytest.mark.parametrize("zeilen", [
    ["ISBN-13: 978-3-00-000000-3", "ISBN-10: 3-00-000000-3"],
    ["ISBN-10: 3-00-000000-3"], ["ISBN-10 3-00-000000-3"], ["ISBN 13: 978-3-00-000000-3"],
    ["ISBN-1O: 3-00-000000-3"], ["ISBN-10: 3-00-000000-3", "ISBN-13:", "978-3-00-000000-3"],
    ["ISBN 978-3-00-00", "0000-3"], ["ISBN 978-3-00-000000-3", "ISBN der gebundenen Ausgabe 2019"],
    ["ISBN", "978-3-00-000000-3"],
])
def test_dieselbe_ausgabe_sperrt_nichts(zeilen):
    assert isbns_im_text(zeilen) == {ISBN}
    assert lese(zeilen, zeilen).isbn == ISBN


@pytest.fixture(scope="module")
def ocr():
    return rapidocr({"faeden_ocr": 2, "ocr_seite": 1280})


@pytest.mark.parametrize("bild", [
    bilder.mittig(bilder.aufdruck("ISBN 978-3-00-000000-3", grund=ROT)),
    bilder.kamerabild((bilder.gedreht(bilder.aufdruck("ISBN 978-3-00-000000-3"), 8), 40, 830)),
], ids=["schwarz_auf_rot", "schraeg_am_rand"])
def test_die_echte_texterkennung_liest_den_aufdruck(ocr, bild):
    leser = Textleser(ocr, gleiche=2, leere=2, versuche=3)
    for _ in range(2):
        leser.lese(bilder.grau_rot(bild))
    assert leser.isbn == ISBN


@pytest.mark.parametrize("seite,weg", [(640, "onnxruntime"), (1280, "onnxruntime"), (640, "openvino")])
def test_die_zeilen_werden_im_verkleinerten_bild_gesucht(monkeypatch, tmp_path, seite, weg):
    """Die Bibliothek übergeht ihre eigene Einstellung dafür."""
    monkeypatch.setenv("KOLOPHON_CACHE", str(tmp_path))
    from rapidocr_onnxruntime.ch_ppocr_det.utils import DetPreProcess

    breiten, vorbereiten = [], DetPreProcess.__call__

    def gemerkt(selbst, bild):
        ergebnis = vorbereiten(selbst, bild)
        breiten.append(ergebnis.shape[-1])
        return ergebnis

    monkeypatch.setattr(DetPreProcess, "__call__", gemerkt)
    ocr = rapidocr({"faeden_ocr": 2, "ocr_seite": seite, "ocr_wege": [weg]})
    ocr(bilder.grau_rot(bilder.mittig(bilder.aufdruck(TEXT))))
    assert breiten == [seite]


def test_wie_oft_gelesen_werden_muss_steht_in_der_konfiguration():
    assert lese([TEXT], [TEXT], gleiche=3).isbn is None
    assert lese([TEXT], [TEXT], [TEXT], gleiche=3).isbn == ISBN
    assert lese([TEXT], [TEXT], [], [], leere=3).isbn == ISBN


def test_mit_dem_scan_karton_passen_fenster_und_strichcodebreite(konfig):
    """gestell/: 160 × 80 mm im Fenster, bei 1920 Bildpunkten Breite 12 je Millimeter, fester Abstand."""
    je_mm = konfig["kamera"]["breite"] / 160
    for breite_, hoehe_ in (konfig["fenster"]["kern"], konfig["fenster"]["rahmen"]):
        assert breite_ <= 160 * je_mm and hoehe_ <= 80 * je_mm
    schmal, weit = konfig["lesen"]["code_breite"]
    # EAN-13 ist bei 100 % 31,35 mm breit und darf 80 bis 200 % groß gedruckt sein
    assert schmal <= 0.8 * 31.35 * je_mm and 2.0 * 31.35 * je_mm <= weit
