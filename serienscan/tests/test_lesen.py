"""Strichcode, gedruckte ISBN und die Regeln, wann eine Nummer zählt."""
import numpy as np
import pytest

import bilder
from bilder import ANDERE, ISBN, ROT
from kolophon_serienscan.aufdruck import Textleser, isbns_im_text, rapidocr
from kolophon_serienscan.leser import Leser
from kolophon_serienscan.strichcode import Strichcodeleser
from kolophon_serienscan.zaehler import Zaehler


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


def test_falsche_pruefziffer_und_anderer_strichcode_zaehlen_nicht():
    assert gelesen(bilder.mittig(bilder.strichcode("4006381333931"))) == set()  # kein Buch


@pytest.mark.parametrize("zeilen,erwartet", [
    (["ISBN 978-3-00-000000-3"], {ISBN}),
    (["ISBN 3-00-000000-3"], {ISBN}),
    (["ISBN 3-00-000000-0"], set()),
    (["978 3 000 00000 3", "Preis 12,80"], {ISBN}),
    (["ISBN 978-3-00-000000-4"], set()),
    (["Auflage 12345678901234"], set()),
    (["ISBN 978-3-00-000000-3", "ISBN 978-3-00-000001-0"], {ISBN, ANDERE}),
])
def test_isbn_im_text(zeilen, erwartet):
    assert isbns_im_text(zeilen) == erwartet


class Nachgestellt:
    """Eine Texterkennung, die der Reihe nach vorgegebene Zeilen liefert."""

    def __init__(self, *lesungen):
        self.lesungen = list(lesungen)

    def __call__(self, bild):
        zeilen = self.lesungen.pop(0) if self.lesungen else []
        return [([[10, 10], [200, 10], [200, 40], [10, 40]], z) for z in zeilen]


LEER = np.zeros((1080, 1920), np.uint8)
TEXT = "ISBN 978-3-00-000000-3"
TEXT_ANDERE = "ISBN 978-3-00-000001-0"


def lese(*lesungen, gleiche=2, leere=2):
    leser = Textleser(Nachgestellt(*lesungen), gleiche, leere)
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


def test_zaehler_eines_je_buch():
    z = Zaehler(gleiche=2, weg=0.7)
    assert [z.nimm(ISBN, t) for t in (0.0, 0.1, 0.2, 0.5)] == [False, True, False, False]
    assert not z.nimm(None, 0.9)  # kurz weg: noch dasselbe
    assert not z.nimm(ISBN, 1.0)
    z.nimm(None, 2.0)  # lang weg
    assert [z.nimm(ISBN, t) for t in (2.1, 2.2)] == [False, True]


class Fest:
    """Schärfe, die nichts mehr sucht."""

    sucht = vorlaeufig = False
    wert = 60

    def schritt(self, grau, isbn, jetzt):
        pass


def laeuft(konfig, ocr, folge):
    """`folge`: Bilder im Abstand von 0,1 s. Zurück: die gezählten ISBNs."""
    text = Textleser(ocr, konfig["lesen"]["gleiche_lesungen"], konfig["lesen"]["leere_lesungen"])
    leser = Leser(konfig["lesen"], Strichcodeleser(), text, Fest())
    gezaehlt = []
    for n, bild in enumerate(folge):
        if isbn := leser.verarbeite(bild, n * 0.1):
            gezaehlt.append(isbn)
        text.abarbeiten()  # statt des eigenen Fadens
    return gezaehlt, leser


def test_leser_zaehlt_ein_gehaltenes_buch_einmal(konfig):
    buch = bilder.mittig(bilder.strichcode())
    leer = bilder.kamerabild()
    gezaehlt, _ = laeuft(konfig, Nachgestellt(), [buch] * 6 + [leer] * 10 + [buch] * 4)
    assert gezaehlt == [ISBN, ISBN]


def test_leser_nimmt_bei_zwei_strichcodes_nichts(konfig):
    zwei = bilder.kamerabild((bilder.strichcode(ISBN), 100, 100), (bilder.strichcode(ANDERE), 1000, 600))
    gezaehlt, leser = laeuft(konfig, Nachgestellt(), [zwei] * 6)
    assert gezaehlt == []
    assert "Zwei" in leser.hinweis


def test_leser_liest_den_aufdruck_wenn_kein_strichcode_da_ist(konfig):
    buch = bilder.mittig(bilder.aufdruck(TEXT))
    gezaehlt, _ = laeuft(konfig, Nachgestellt([TEXT], [TEXT]), [buch] * 30)
    assert gezaehlt == [ISBN]


def test_leser_sagt_wenn_es_zu_dunkel_ist(konfig):
    _, leser = laeuft(konfig, Nachgestellt(), [bilder.kamerabild(grund=10)] * 3)
    assert "dunkel" in leser.hinweis


@pytest.fixture(scope="module")
def ocr():
    return rapidocr({"faeden_ocr": 2, "ocr_seite": 960})


@pytest.mark.parametrize("bild", [
    bilder.mittig(bilder.aufdruck("ISBN 978-3-00-000000-3", grund=ROT)),
    bilder.kamerabild((bilder.gedreht(bilder.aufdruck("ISBN 978-3-00-000000-3"), 8), 40, 830)),
], ids=["schwarz_auf_rot", "schraeg_am_rand"])
def test_die_echte_texterkennung_liest_den_aufdruck(ocr, bild):
    leser = Textleser(ocr, gleiche=2, leere=2)
    for _ in range(2):
        leser.lese(bilder.grau_rot(bild))
    assert leser.isbn == ISBN


def test_zwei_im_bild_setzen_die_zaehlung_zurueck():
    z = Zaehler(gleiche=2, weg=0.7)
    assert not z.nimm(ISBN, 0.0)
    z.verwirf()
    assert not z.nimm(ISBN, 0.1)
    assert z.nimm(ISBN, 0.2)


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
