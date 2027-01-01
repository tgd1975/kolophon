"""Der Name der Reihe zur ISSN aus der Zeitschriftendatenbank: nur die ISSN geht hinaus.

Die Antwort ist nachgebaut wie die echte (MARC21-xml über SRU), mit erfundenen Sätzen.
"""
import threading
import time
import tomllib
from urllib.parse import parse_qs, urlsplit

import pytest
from kolophon_pipeline.kataloge.netz import KatalogNichtErreichbar

from conftest import WURZEL
from kolophon_serienscan.katalog import Nachschlagen
from kolophon_serienscan import zdb

ISSN = "1234-5679"


def feld(tag, **teile):
    inhalt = "".join(f'<subfield code="{code}">{wert}</subfield>' for code, wert in teile.items())
    return f'<datafield tag="{tag}" ind1=" " ind2=" ">{inhalt}</datafield>'


def antwort(*saetze):
    records = "".join(
        f'<record><recordData><record xmlns="http://www.loc.gov/MARC21/slim">{"".join(felder)}'
        "</record></recordData></record>" for felder in saetze)
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            '<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/">'
            f"<numberOfRecords>{len(saetze)}</numberOfRecords><records>{records}</records>"
            "</searchRetrieveResponse>")


BAND = feld("338", b="nc")
ONLINE = feld("338", b="cr")
MEHRERE = antwort(
    [feld("022", a=ISSN), feld("245", a="Jahrbuch der Nacht", n="[Mikrofilm]"), feld("338", b="he")],
    [feld("022", a="0000-006X"), feld("245", a="Ein anderes"), BAND],
    [feld("022", a=ISSN), feld("245", a="&#152;Das&#156; Jahrbuch", b="Blätter einer Runde"), BAND],
    [feld("022", a=ISSN), feld("245", a="Jahrbuch online"), ONLINE],
)


@pytest.fixture(scope="module")
def kataloge():
    with (WURZEL / "config" / "kataloge.toml").open("rb") as datei:
        return tomllib.load(datei)


def test_die_anfrage_nennt_nur_die_issn():
    url = zdb.url(ISSN, 5)
    assert url.startswith("https://services.dnb.de/sru/zdb?")
    assert parse_qs(urlsplit(url).query) == {
        "version": ["1.1"], "operation": ["searchRetrieve"], "query": [f"iss={ISSN}"],
        "recordSchema": ["MARC21-xml"], "maximumRecords": ["5"]}


def test_der_name_kommt_vom_gedruckten_satz_mit_dieser_issn():
    assert zdb.lies(MEHRERE, ISSN) == "Das Jahrbuch – Blätter einer Runde"


def test_ohne_gedruckten_satz_gilt_der_erste_mit_dieser_issn():
    nur_online = antwort([feld("022", a=ISSN), feld("245", a="Nur online"), ONLINE])
    assert zdb.lies(nur_online, ISSN) == "Nur online"


def test_ein_satz_ohne_diese_issn_nennt_keinen_namen():
    fremd = antwort([feld("022", a="0000-006X"), feld("245", a="Ein anderes"), BAND])
    assert zdb.lies(fremd, ISSN) is None
    assert zdb.lies(antwort(), ISSN) is None


@pytest.mark.parametrize("unbrauchbar", ["", "kein xml", "<a/>", '<!DOCTYPE x [<!ENTITY y "z">]><x/>'])
def test_unbrauchbare_antwort(unbrauchbar):
    with pytest.raises(ValueError):
        zdb.lies(unbrauchbar, ISSN)


def abrufer_fuer(gefragt, ergebnis):
    def abrufer(kennung, zeitlimit):
        assert kennung == "catalog-client/1.0" and zeitlimit <= 4

        def abruf(url):
            gefragt.append(url)
            if isinstance(ergebnis, Exception):
                raise ergebnis
            return ergebnis

        return abruf

    return abrufer


def test_reihe_zur_issn(kataloge):
    gefragt = []
    nachschlagen = Nachschlagen(kataloge, 4, abrufer_fuer(gefragt, (200, MEHRERE)), schlaf=lambda s: None)
    assert nachschlagen.reihe(ISSN) == "Das Jahrbuch – Blätter einer Runde"
    (url,) = gefragt
    assert ISSN in url
    assert not any(wort in url.lower() for wort in ("kolophon", "serienscan", "probe"))


@pytest.mark.parametrize("ergebnis", [(500, ""), (200, "kein xml"), KatalogNichtErreichbar("Timeout")])
def test_fehler_ergeben_keinen_namen(kataloge, ergebnis):
    assert Nachschlagen(kataloge, 4, abrufer_fuer([], ergebnis), schlaf=lambda s: None).reihe(ISSN) is None


@pytest.mark.parametrize("falsch", ["1234-5678", "12345679", "1234-5679 or tit=x", ""])
def test_nur_eine_richtige_issn_geht_hinaus(kataloge, falsch):
    gefragt = []
    assert Nachschlagen(kataloge, 4, abrufer_fuer(gefragt, (200, MEHRERE))).reihe(falsch) is None
    assert gefragt == []


def test_die_zeitgrenze_gilt_auch_hier(kataloge):
    haengt = threading.Event()

    def abrufer(kennung, zeitlimit):
        return lambda url: haengt.wait(5) and (200, "")

    anfang = time.monotonic()
    assert Nachschlagen(kataloge, 0.2, abrufer).reihe(ISSN) is None
    assert time.monotonic() - anfang < 2
    haengt.set()


def test_die_zdb_hat_keinen_eigenen_abstand(kataloge):
    assert "zdb" not in kataloge  # sie liegt am Rechner der DNB


def test_zwischen_zwei_abfragen_am_selben_rechner_liegt_der_abstand(kataloge):
    pausen = []
    nachschlagen = Nachschlagen(kataloge, 4, abrufer_fuer([], (200, MEHRERE)), schlaf=pausen.append)
    nachschlagen.reihe(ISSN)
    nachschlagen.reihe(ISSN)
    assert pausen == [pytest.approx(kataloge["dnb"]["abstand_sekunden"], abs=0.5)]
