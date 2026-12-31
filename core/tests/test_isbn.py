import time

import pytest
from hypothesis import given, strategies as st

from kolophon_core.isbn import isbn13, sprache_der_gruppe


def mit_pruefziffer(zwoelf):
    summe = sum(int(z) * (3 if i % 2 else 1) for i, z in enumerate(zwoelf))
    return zwoelf + str(-summe % 10)


@pytest.mark.parametrize(
    "eingabe, erwartet",
    [
        ("9783000000010", "9783000000010"),
        ("978-3-00-000001-0", "9783000000010"),
        ("ISBN 978 3 00 000001 0", "9783000000010"),
        ("ISBN-13: 978-3-00-000001-0", "9783000000010"),
        ("3-00-000001-1", "9783000000010"),  # ISBN-10 wird zu 13 Stellen
        ("ISBN-10: 3000000011", "9783000000010"),
        ("000000006X", "9780000000064"),  # Prüfziffer X
        ("000000006x", "9780000000064"),
        ("9791000000008", "9791000000008"),
        ("978‐3‐00‐000001‐0", "9783000000010"),  # typografische Trennstriche
    ],
)
def test_gueltige_isbn_wird_vereinheitlicht(eingabe, erwartet):
    assert isbn13(eingabe) == erwartet


@pytest.mark.parametrize(
    "eingabe",
    [
        None,
        "",
        "9783000000011",  # falsche Prüfziffer
        "3000000016",
        "300000001",  # zu kurz
        "97830000000100",  # zu lang
        "4006381333931",  # gültige EAN, aber kein Buch
        "9790000000001",  # ISMN für Noten, keine ISBN
        "X000000006",
        "0X80000000",  # X mitten drin, die Prüfsumme ginge auf
        "9783000O00010",  # O statt Null wird nicht geraten
        "Preis 9783000000010",
        "978300000001０",  # Ziffer in voller Breite
    ],
)
def test_ungueltiges_ergibt_none(eingabe):
    assert isbn13(eingabe) is None


@given(st.text(alphabet="0123456789", min_size=9, max_size=9))
def test_isbn13_zweimal_anwenden_aendert_nichts(rumpf):
    voll = mit_pruefziffer("978" + rumpf)
    assert isbn13(voll) == voll
    assert isbn13(isbn13(voll)) == voll


@given(st.text(max_size=20))
def test_jedes_ergebnis_ist_13stellig_oder_none(text):
    ergebnis = isbn13(text)
    assert ergebnis is None or (len(ergebnis) == 13 and isbn13(ergebnis) == ergebnis)


def test_lange_eingaben_werden_sofort_abgewiesen():
    assert isbn13("ISBN 978-3-00-000001-0" + " " * 40 + "x") is None
    assert isbn13("978-3-00-000001-0".ljust(41)) is None
    beginn = time.perf_counter()
    for text in (" " * 100_000 + "x", "1 " * 100_000, "ISBN" + " " * 100_000):
        assert isbn13(text) is None
    assert time.perf_counter() - beginn < 0.5


@pytest.mark.parametrize("isbn, sprache", [
    ("9783000000010", "de"), ("9782000000013", "fr"), ("9780000000019", None), (None, None), ("", None),
])
def test_die_laendergruppe_nennt_die_sprache(isbn, sprache):
    assert sprache_der_gruppe(isbn, {"9783": "de", "9782": "fr"}) == sprache
