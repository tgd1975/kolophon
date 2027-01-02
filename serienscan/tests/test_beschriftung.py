"""Mehrere gedruckte ISBN: Steht direkt bei einer, dass sie zu einer anderen Ausgabe gehört, fällt sie
weg (#67). Im Zweifel bleibt sie.

Alle Nummern und Titel sind erfunden.
"""
import numpy as np
import pytest

import bilder
from bilder import ANDERE, ISBN
from nachgestellt import DRITTE, TEXT, TEXT_ANDERE, Texterkennung
from kolophon_serienscan.aufdruck import Textleser, isbns_im_text, rapidocr
from kolophon_serienscan.beschriftung import isbns_dieser_ausgabe

A, B = "978-3-00-000000-3", "978-3-00-000001-0"  # ISBN und ANDERE, gedruckt
C = "978-3-00-000002-7"  # DRITTE
LEER = np.zeros((1080, 1920), np.uint8)


def uebrig(*zeilen):
    return isbns_dieser_ausgabe(zeilen, isbns_im_text)


@pytest.mark.parametrize("zeile", [
    f"ISBN der Originalausgabe: {B}", f"ISBN der englischen Originalausgabe {B}",
    f"ISBN des Originals: {B}", f"Nummer des Originals: {B}", f"Nr. des Originals {B}", f"Original-ISBN: {B}",
    f"ISBN of the original edition: {B}", f"ISBNderOriginalausgabe{B}", f"{B} (ISBN der Originalausgabe)",
    "ISBN PDF: 3-00-000001-1",
    f"ISBN E-Book: {B}", f"E-Book-ISBN {B}", f"E-ISBN {B}", f"eISBN: {B}", f"ISBN {B} (E-Book)",
    f"ISBN {B} (epub)", f"ISBN {B} PDF", f"ePUB: {B}", f"ISBN (E-PUB) {B}", f"E-Book-Ausgabe: {B}",
    f"ISBN {B} (E-Book) € 4,99",
    f"ISBN des Gesamtwerks: {B}", f"ISBN Gesamtwerk {B}", f"ISBN {B} (Gesamtwerk)",
    f"Gesamtwerk: ISBN-13: {B}",
    f"ISBN {B} (E-B00k)", f"ISBN der Origina1ausgabe: {B}",
    f"ISBN der 0riginalausgabe: {B}", f"0riginal-ISBN {B}", f"ISBN {B}eBook",  # wie die Texterkennung sie liest
])
def test_in_derselben_zeile_faellt_die_andere_ausgabe_weg(zeile):
    assert isbns_im_text([zeile]) == {ANDERE}  # die Nummer wird gelesen
    assert uebrig(f"ISBN {A}", zeile) == {ISBN}
    assert uebrig(zeile, f"ISBN {A}") == {ISBN}


@pytest.mark.parametrize("davor", [
    "ISBN der Originalausgabe:", "Nummer des Originals:", "E-Book:", "ISBN E-Book", "ePUB:",
    "ISBN des Gesamtwerks", "Gesamtwerk:",
])
@pytest.mark.parametrize("nummer", [B, f"ISBN {B}"])
def test_die_beschriftung_davor_zaehlt(davor, nummer):
    assert uebrig(f"ISBN {A}", davor, nummer) == {ISBN}


@pytest.mark.parametrize("zeile", [
    f"ISBN {A}, E-Book: {B}", f"ISBN {A} (Print); ISBN {B} (E-Book)", f"ISBN {A} | ISBN E-Book {B}",
    f"ISBN {A}, {B} (epub)",
])
def test_zwei_nummern_in_einer_zeile(zeile):
    assert uebrig(zeile) == {ISBN}


def test_von_drei_bleiben_zwei():
    assert uebrig(f"ISBN {A}", f"ISBN {B}", f"ISBN E-Book: {C}") == {ISBN, ANDERE}


@pytest.mark.parametrize("zeilen", [
    # Das Taschenbuch ist selbst die Originalausgabe
    [f"Originalausgabe ISBN {A}", f"ISBN {B}"],
    [f"ISBN {A} Originalausgabe", f"ISBN {B}"],
    ["Originalausgabe", f"ISBN {A}", f"ISBN {B}"],
    ["Originalausgabe:", f"ISBN {A}", f"ISBN {B}"],
    [f"ISBN Originalausgabe {A}", f"ISBN {B}"],
    # Der Satz spricht vom Werk, nicht von der Nummer daneben
    ["Titel der Originalausgabe: The Garden of Numbers", f"ISBN {A}", f"ISBN {B}"],
    ["Titel der Originalausgabe:", f"ISBN {A}", f"ISBN {B}"],
    ["Die Originalausgabe erschien 1957 bei Muster, London.", f"ISBN {A}", f"ISBN {B}"],
    [f"Die Originalausgabe erschien 1957 bei Muster. ISBN {A}", f"ISBN {B}"],
    ["Umschlag der Originalausgabe:", f"ISBN {A}", f"ISBN {B}"],
    # Werbung für andere Ausgaben
    [f"ISBN {A} Auch als E-Book erhältlich", f"ISBN {B}"],
    ["Auch als E-Book erhältlich:", f"ISBN {A}", f"ISBN {B}"],
    [f"ISBN {A} (Buch + E-Book)", f"ISBN {B}"],
    # Nach der Nummer in eigener Zeile, oder eine Beschriftung ohne Doppelpunkt und ohne „ISBN“
    [f"ISBN {A}", "(E-Book)", f"ISBN {B}"],
    ["E-Book", f"{A}", f"ISBN {B}"],
    # Zwei Beschriftungen übereinander: Welche zu welcher gehört, ist offen
    ["Print:", "E-Book:", A, B],
    # Die Nummer davor nennt sich selbst anders
    ["E-Book:", f"ISBN {A} (Print)", f"ISBN {B}"],
    # Welches Wort zu welcher Nummer gehört, ist offen
    [f"ISBN {A} E-Book {B}"],
    # Eine fremde Zeile zwischen Beschriftung und Nummer hebt den Bezug auf
    [f"ISBN {A}", "ISBN E-Book:", "Musterverlag", f"ISBN {B}"],
    [f"ISBN {A}", "ISBN E-Book:", "Musterverlag", B],
    # Das Buch kann selbst die Gesamtausgabe sein
    [f"ISBN {A}", f"ISBN {B} (Gesamtausgabe)"],
    [f"Gesamtausgabe ISBN {A}", f"ISBN {B}"],
    ["Gesamtausgabe:", f"ISBN {A}", f"ISBN {B}"],
    # „Gesamtwerk“ nicht als Beschriftung der Nummer
    ["Das Gesamtwerk", f"ISBN {A}", f"ISBN {B}"],
    [f"Das Gesamtwerk in zwei Bänden ISBN {A}", f"ISBN {B}"],
    # Einmal so, einmal so
    [f"ISBN {A}", f"E-Book: ISBN {A}", f"ISBN {B}"],
], ids=lambda z: " / ".join(z)[:50])
def test_im_zweifel_bleiben_beide(zeilen):
    assert uebrig(*zeilen) == {ISBN, ANDERE}


def test_faellt_jede_weg_gilt_die_regel_nicht():
    assert uebrig(f"ISBN {A} (E-Book)", f"ISBN {B} (PDF)") == {ISBN, ANDERE}


@pytest.mark.parametrize("zeile", [f"ISBN {A} (E-Book)", f"ISBN des Originals: {A}", f"Gesamtwerk: {A}"])
def test_eine_allein_bleibt_wie_bisher(zeile):
    assert uebrig(zeile) == {ISBN}


def test_ohne_nummer_bleibt_nichts():
    assert uebrig("ISBN E-Book:", "Der Garten der Zahlen") == set()


def lese(*lesungen):
    leser = Textleser(Texterkennung(*lesungen), 2, 2, 3)
    for _ in lesungen:
        leser.lese(LEER)
    return leser


def test_die_uebrige_zaehlt_nach_den_ueblichen_gleichen_lesungen():
    seite = [TEXT, f"ISBN E-Book: {B}"]
    assert lese(seite).isbn is None
    leser = lese(seite, seite)
    assert (leser.isbn, leser.zwei, leser.mehrere) == (ISBN, False, frozenset())
    assert [z.befund for z in leser.lesungen] == ["gelesen", "gelesen"]


def test_nach_dem_ausschliessen_wird_weiter_das_ganze_bild_gelesen():
    """Im Ausschnitt um die eine Zeile fehlte sonst die Beschriftung der anderen."""
    ocr = Texterkennung(*[[TEXT, f"ISBN E-Book: {B}"]] * 3)
    leser = Textleser(ocr, 2, 2, 3)
    for _ in range(3):
        leser.lese(LEER)
    assert [b.shape for b in ocr.bilder] == [LEER.shape] * 3


def test_mehrere_erst_nach_zwei_gleichen_mengen():
    zwei, andere_zwei = [TEXT, TEXT_ANDERE], [TEXT, f"ISBN {C}"]
    assert lese(zwei).mehrere == frozenset()
    assert lese(zwei, zwei).mehrere == {ISBN, ANDERE}
    assert lese(zwei, andere_zwei).mehrere == frozenset()
    assert lese(zwei, [], zwei).mehrere == frozenset()
    assert lese(zwei, [TEXT], zwei).mehrere == frozenset()
    assert lese(zwei, andere_zwei, andere_zwei).mehrere == {ISBN, DRITTE}


@pytest.fixture(scope="module")
def ocr():
    return rapidocr({"faeden_ocr": 2, "ocr_seite": 1280})


@pytest.mark.parametrize("zeilen,erwartet", [
    ([f"ISBN {A}", f"ISBN der Originalausgabe: {B}"], {ISBN}),
    ([f"ISBN {A}", "E-Book:", f"ISBN {B}"], {ISBN}),
    ([f"ISBN {A}", f"ISBN {B} (E-Book)"], {ISBN}),
    (["Originalausgabe", f"ISBN {A}", f"ISBN {B}"], {ISBN, ANDERE}),
], ids=["original", "ebook_davor", "ebook_dahinter", "originalausgabe_allein"])
def test_die_echte_texterkennung_liefert_die_beschriftung(ocr, zeilen, erwartet):
    teile = [(bilder.aufdruck(z), 200, 200 + 150 * n) for n, z in enumerate(zeilen)]
    gelesen = [text for _, text in ocr(bilder.grau_rot(bilder.kamerabild(*teile)))]
    assert isbns_dieser_ausgabe(gelesen, isbns_im_text) == erwartet, gelesen
