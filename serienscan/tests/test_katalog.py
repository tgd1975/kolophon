"""Der Titel zur ISBN: nur die ISBN geht hinaus, und nur so lange, wie die Zeitgrenze erlaubt."""
import json
import threading
import time
import tomllib

import pytest
from kolophon_pipeline.kataloge.netz import KatalogNichtErreichbar

from conftest import WURZEL
from nachgestellt import ISBN
from kolophon_serienscan.katalog import Nachschlagen


@pytest.fixture(scope="module")
def kataloge():
    with (WURZEL / "config" / "kataloge.toml").open("rb") as datei:
        return tomllib.load(datei)


def openlibrary(titel):
    return json.dumps({"docs": [{"author_name": ["Vera Muster"], "editions": {"docs": [
        {"key": "/books/X1", "title": titel, "language": ["ger"]}]}}]})


def test_fragt_der_reihe_nach_nur_mit_der_isbn(kataloge):
    gefragt = []

    def abrufer(kennung, zeitlimit):
        assert kennung == kataloge["kennung"] and zeitlimit <= 4

        def abruf(url):
            gefragt.append(url)
            if "dnb" in url:
                raise KatalogNichtErreichbar("Timeout")
            return 200, openlibrary("Der Garten der Zahlen")

        return abruf

    saetze = Nachschlagen(kataloge, 4, abrufer, schlaf=lambda s: None)(ISBN)
    assert [(s["titel"], s["autoren"]) for s in saetze] == [("Der Garten der Zahlen", ["Vera Muster"])]
    assert "services.dnb.de" in gefragt[0] and "sru.k10plus.de" in gefragt[1] and "openlibrary.org" in gefragt[2]
    for url in gefragt:
        assert ISBN in url
        assert not any(wort in url.lower() for wort in ("kolophon", "serienscan", "probe"))


def test_ohne_antwort_in_der_zeit_nichts(kataloge):
    haengt = threading.Event()

    def abrufer(kennung, zeitlimit):
        return lambda url: haengt.wait(5) and (200, "")

    anfang = time.monotonic()
    assert Nachschlagen(kataloge, 0.2, abrufer)(ISBN) == []
    assert time.monotonic() - anfang < 2
    haengt.set()


def test_unbrauchbare_antworten_und_fehler_ergeben_nichts(kataloge):
    for antwort in [(200, "kein json"), (500, ""), (200, json.dumps({"docs": []}))]:
        nachschlagen = Nachschlagen(kataloge, 4, lambda *a: lambda url: antwort, schlaf=lambda s: None)
        assert nachschlagen(ISBN) == []


def test_etwas_anderes_als_eine_isbn_geht_nie_hinaus(kataloge):
    def abrufer(kennung, zeitlimit):
        raise AssertionError("darf nicht fragen")

    assert Nachschlagen(kataloge, 4, abrufer)("Vera Muster") == []
