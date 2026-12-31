"""Welcher Katalog wann gefragt wird und wann das Modell wählen muss."""
import json
from urllib.parse import urlsplit

import pytest

from hilfen import CONFIG, WURZEL, Speicher, Uhr
from kolophon_pipeline import ausgaben, konfiguration
from kolophon_pipeline.kataloge import KatalogDienst, netz
from kolophon_pipeline.kataloge.basis import Suche
from kolophon_pipeline.tabellen import Tabellen

LEERES_SRU = '<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/"/>'
HOSTS = {"dnb": "services.dnb.de", "bnf": "catalogue.bnf.fr", "openlibrary": "openlibrary.org"}
ISBN = "9783000000010"


def _treffer(titel="T", isbn=ISBN) -> str:
    return json.dumps({"docs": [{"title": titel, "editions": {"docs": [
        {"key": "/books/OL1M", "title": titel, "isbn": [isbn]}]}}]})


def _leer(quelle: str) -> str:
    return '{"docs": []}' if quelle == "openlibrary" else LEERES_SRU


class Abruf:
    """Antwortet je Katalog; ohne Vorgabe findet er nichts."""

    def __init__(self, **antworten):
        self.antworten, self.gefragt, self.urls = antworten, [], []

    def __call__(self, url):
        quelle = next(q for q, host in HOSTS.items() if urlsplit(url).netloc == host)
        self.gefragt.append(quelle)
        self.urls.append(url)
        antwort = self.antworten.get(quelle, (200, _leer(quelle)))
        if callable(antwort):
            antwort = antwort(url)
        if isinstance(antwort, Exception):
            raise antwort
        return antwort


def _dienst(abruf):
    konfig = konfiguration.laden(CONFIG, WURZEL / "prompts")
    return KatalogDienst(Tabellen(Speicher(), "probe"), konfig.kataloge, abruf, Uhr(),
                         schlaf=lambda s: None)


@pytest.mark.parametrize("sprache, reihenfolge", [
    ("de", ["dnb", "openlibrary"]), ("fr", ["bnf", "openlibrary"]), ("en", ["openlibrary"]),
    ("ru", ["openlibrary"]), (None, ["openlibrary"]),
])
def test_reihenfolge_je_sprache(sprache, reihenfolge):
    abruf = Abruf()
    dienst = _dienst(abruf)
    treffer, vollstaendig = dienst.suchen(Suche(titel="T"), sprache, dienst.frage)
    assert abruf.gefragt == reihenfolge and vollstaendig and treffer.saetze == ()


def test_nach_dem_ersten_treffer_fragt_keiner_weiter():
    abruf = Abruf(dnb=(200, LEERES_SRU), openlibrary=(200, _treffer()))
    dienst = _dienst(abruf)
    treffer, _ = dienst.suchen(Suche(titel="T"), "en", dienst.frage)
    assert treffer.saetze and abruf.gefragt == ["openlibrary"]


@pytest.mark.parametrize("ausfall", [
    (503, ""), netz.KatalogNichtErreichbar("URLError"), (200, "<html>Wartung</html>"),
], ids=["status", "netz", "unlesbar-mit-200"])
def test_faellt_der_erste_aus_antwortet_der_naechste(ausfall):
    abruf = Abruf(dnb=ausfall, openlibrary=(200, _treffer()))
    dienst = _dienst(abruf)
    treffer, vollstaendig = dienst.suchen(Suche(titel="T"), "de", dienst.frage)
    assert treffer.saetze[0]["titel"] == "T" and not vollstaendig
    assert abruf.gefragt[-1] == "openlibrary"


def test_ausfall_ohne_treffer_bleibt_offen():
    dienst = _dienst(Abruf(openlibrary=(503, "")))
    wahl = ausgaben.bestimmen(dienst, dienst.frage, _nie, titel="T", autor=None, verlag=None,
                              sprache="en", isbn=None, grenzen=_grenzen())
    assert (wahl.abfrage, wahl.kandidaten, wahl.treffer) == ("offen", (), None)


def _grenzen():
    return konfiguration.laden(CONFIG, WURZEL / "prompts").ki["aufgaben"]["ausgabe_waehlen"]


def _nie(*args):
    raise AssertionError("Das Modell war nicht gefragt")


def test_findet_die_isbn_nichts_sucht_der_titel():
    def nur_titel(url):
        return (200, _treffer()) if "title=" in url else (200, _leer("openlibrary"))

    abruf = Abruf(openlibrary=nur_titel)
    dienst = _dienst(abruf)
    gefragt = []
    wahl = ausgaben.bestimmen(
        dienst, dienst.frage, lambda *a: gefragt.append(a), titel="T", autor=None, verlag=None,
        sprache="en", isbn="9783000000027", grenzen=_grenzen())
    assert len(abruf.urls) == 2 and "isbn=" in abruf.urls[0] and "title=" in abruf.urls[1]
    # Nach dem Titel gefunden: Auch ein einziger Treffer wird nicht ungeprüft genommen
    assert len(gefragt) == 1 and wahl.gewaehlt is None and len(wahl.kandidaten) == 1


@pytest.mark.parametrize("isbn_im_katalog, ohne_modell", [(ISBN, True), ("9783000000027", False)],
                         ids=["dieselbe", "fremde"])
def test_einziger_treffer_zur_isbn_gilt_nur_mit_dieser_isbn(isbn_im_katalog, ohne_modell):
    dienst = _dienst(Abruf(openlibrary=(200, _treffer(isbn=isbn_im_katalog))))
    gefragt = []
    wahl = ausgaben.bestimmen(
        dienst, dienst.frage, lambda *a: gefragt.append(a), titel=None, autor=None, verlag=None,
        sprache="en", isbn=ISBN, grenzen=_grenzen())
    assert (wahl.gewaehlt == 0, not gefragt) == (ohne_modell, ohne_modell)


def test_abruf_nur_ueber_https_und_mit_neutraler_kennung(monkeypatch):
    import io
    import urllib.error
    import urllib.request

    konfig = konfiguration.laden(CONFIG, WURZEL / "prompts")
    abruf = netz.abrufer(konfig.kataloge["kennung"], 5)
    gesendet = []

    def oeffnen(oeffner, sendung, timeout):
        gesendet.append((sendung.get_header("User-agent"), timeout))
        raise urllib.error.HTTPError(sendung.full_url, 429, "x", {}, io.BytesIO(b""))

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", oeffnen)
    with pytest.raises(ValueError):
        abruf("http://openlibrary.org/x")
    assert not gesendet
    assert abruf("https://openlibrary.org/x") == (429, "")
    assert gesendet == [(konfig.kataloge["kennung"], 5)]


@pytest.mark.parametrize("antworten, isbn, titel, treffer", [
    ({}, ISBN, None, None),  # nur nach der ISBN gesucht
    ({}, None, "T", 0),
    ({"openlibrary": (200, _treffer())}, None, "T", 1),
    ({"dnb": (503, ""), "openlibrary": (200, _treffer())}, None, "T", None),  # einer antwortete nicht
    ({"dnb": (503, "")}, None, "T", None),
], ids=["ohne-titel", "keine", "einer", "ausfall-mit-treffer", "ausfall-ohne-treffer"])
def test_treffer_zaehlen_nur_nach_einer_vollstaendigen_suche_nach_titel(antworten, isbn, titel, treffer):
    """B1, P1: Sonst hieße ein Buch „selten“, nach dem gar nicht oder nur halb gesucht wurde."""
    dienst = _dienst(Abruf(**antworten))
    wahl = ausgaben.bestimmen(dienst, dienst.frage, lambda *a: None, titel=titel, autor=None, verlag=None,
                              sprache="de", isbn=isbn, grenzen=_grenzen())
    assert wahl.treffer == treffer


@pytest.mark.parametrize("sprache, isbn, erster", [
    (None, "9783000000010", "dnb"),
    (None, "9782000000013", "bnf"),
    (None, "9780000000019", "openlibrary"),
    (None, None, "openlibrary"),
    ("en", "9783000000010", "openlibrary"),  # die erkannte Sprache geht vor
])
def test_ohne_erkannte_sprache_ordnet_die_isbn_gruppe_die_kataloge(sprache, isbn, erster):
    abruf = Abruf()
    dienst = _dienst(abruf)
    ausgaben.bestimmen(dienst, dienst.frage, _nie, titel="T", autor=None, verlag=None,
                       sprache=sprache, isbn=isbn, grenzen=_grenzen())
    assert abruf.gefragt[0] == erster
