"""Hefte ohne ISBN: ISSN und Reclam-Nummer. Alle Nummern und Titel sind erfunden."""
import pytest

from kolophon_core.hefte import (
    Kennzeichen, issn_aus_strichcode, ist_reclam_heft, kennzeichen_im_text, reclam_isbn,
)
from kolophon_core.isbn import isbn13
from kolophon_core.serienscan import Kastenbuch, waehlbar_fuer_heft

ISSN = Kennzeichen("issn", "1234-5679")
RECLAM = Kennzeichen("reclam", "99991")


@pytest.mark.parametrize("code,erwartet", [
    ("9771234567003", "1234-5679"),
    ("9770000006005", "0000-006X"),  # Prüfziffer zehn
    ("9771234567004", None),  # Prüfziffer des Strichcodes
    ("9783000000003", None),  # ein Buch
    ("4012345678901", None),  # Code einer Zeitschrift ohne ISSN: sagt nichts
    ("977123456700", None),
    ("977123456700x", None),
])
def test_issn_aus_dem_strichcode(code, erwartet):
    assert issn_aus_strichcode(code) == erwartet


@pytest.mark.parametrize("zeile", [
    "ISSN 1234-5679", "ISSN1234-5679", "ISSN: 1234–5679", "1SSN1234-5679", "lSSN 1234 5679",
    "ISSN-L 1234-5679", "ISSN (Print) 1234-5679", "issn 12345679", "Issn1234-5679",
])
def test_issn_im_text(zeile):
    assert kennzeichen_im_text(["Jahrbuch", zeile]) == ISSN


def test_issn_mit_x():
    assert kennzeichen_im_text(["ISSN 0000-006x"]) == Kennzeichen("issn", "0000-006X")


@pytest.mark.parametrize("zeilen", [
    ["ISSN 1234-5678"],  # falsche Prüfziffer
    ["1234-5679"],  # ohne „ISSN“
    ["ISSN 1234-56790"],  # längere Zahl
    ["ISSN 1234-5679", "ISSN 0000-006X"],  # zwei verschiedene: offen
    [],
])
def test_keine_issn(zeilen):
    assert kennzeichen_im_text(zeilen) is None


@pytest.mark.parametrize("zeilen", [
    ["ReclamBestell-Nr.99991"],
    ["Reclam Bestell-Nr:99991"],
    ["ReclamBestell-NR99991"],
    ["RECLAM", "Bestell-Nr. 99991"],
    ["Rec1am", "Beste11-Nr.99991"],
    ["Universal-Bibliothek Nr. 99991"],
    ["UniversalBibliothekNr.99991"],
    ["Universal-Bibliothek", "Nr.99991"],
    ["Universal-Bib1iothek Nr. 99991"],
    ["Reclam", "Bestell-Nr. 099991"],
    ["Universal-Bibliothek Nr. 99991/92"],  # Doppelnummer: die erste
    ["Universal-Bibliothek Nr. 99991 [2]"],
    ["Universal-Bibliothek Nr. 99991", "Reclam Bestell-Nr. 99991"],
    # Ohne Abstände und in gemischter Schreibung
    ["RECLAMBESTELL-NR99991"],
    ["reclambestell-nr.99991"],
    ["UNIVERSALBIBLIOTHEKNR99991"],
])
def test_reclam_nummer_im_text(zeilen):
    assert kennzeichen_im_text(zeilen) == RECLAM


@pytest.mark.parametrize("zeilen", [
    ["Bestell-Nr. 99991"],  # ohne „Reclam“ oder „Universal-Bibliothek“
    ["Bibliothek Nr. 99991"],
    ["Reclam", "Inventar Nr. 99991"],
    ["Reclam", "99991"],
    ["Reclam Bestell-Nr. 9999912"],  # zu lang
    ["Reclam Bestell-Nr. 999l"],  # eine Ziffer nicht gelesen: keine halbe Nummer
    ["Reclam Bestell-Nr. 99O91"],
    ["Reclam Bestell-Nr. 0"],
    ["Reclam Bestell-Nr. 99991", "Bestell-Nr. 99992"],  # zwei verschiedene: offen
])
def test_keine_reclam_nummer(zeilen):
    assert kennzeichen_im_text(zeilen) is None


def test_reclam_geht_vor_issn():
    assert kennzeichen_im_text(["ISSN 1234-5679", "Reclam Bestell-Nr. 99991"]) == RECLAM


@pytest.mark.parametrize("nummer,isbn", [("99991", "9783150999912"), ("99992", "9783150999929")])
def test_isbn_zur_reclam_nummer(nummer, isbn):
    assert reclam_isbn(nummer) == isbn == isbn13(isbn)


@pytest.mark.parametrize("reihe,band,erwartet", [
    ("Reclams Universal-Bibliothek", "Nr. 99991", True),
    ("Universal-Bibliothek", "99991", True),
    ("Universal-Bibliothek", "99991/92", True),
    ("Universal-Bibliothek", "Nr. 99992", False),  # andere Nummer
    ("Universal-Bibliothek", None, False),
    ("Bücher der Nacht", "99991", False),
    (None, "99991", False),
])
def test_reclam_heft_laut_katalog(reihe, band, erwartet):
    assert ist_reclam_heft({"reihe": reihe, "band": band}, "99991") is erwartet


@pytest.mark.parametrize("angaben,erwartet", [
    ({}, True),
    ({"gescannt": "9783000000003"}, False),
    ({"bestaetigt": True}, False),  # Ausgabe oder Angaben von Hand
])
def test_welche_buecher_fuer_ein_heft_zur_wahl_stehen(angaben, erwartet):
    assert waehlbar_fuer_heft(Kastenbuch("E1", {"kasten": "K01"}, **angaben)) is erwartet
