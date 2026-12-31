"""results und changes: Seiten nach Nummer, nur bis zum Stand der Pipeline."""
import pytest

from tabellendaten import aenderung, meldung

WEGE = [("results", "rueckmeldungen", "letzte_rueckmeldung", meldung),
        ("changes", "aenderungen", "letzte_aenderung", aenderung)]


@pytest.fixture(params=WEGE, ids=[w[0] for w in WEGE])
def weg(request, welt):
    pfad, tabelle, letzte, zeile = request.param
    welt.tabellen.schreibe("probe-a", tabelle, zeile(3), zeile(1), zeile(2, geloescht=True),
                           zeile(4), zeile(5))
    welt.stand(**{letzte: 4})  # 5 ist noch nicht freigegeben

    def lies(abfrage=""):
        return welt.api().get(f"/v1/{pfad}{abfrage}")

    return lies


def seite(antwort):
    wert = antwort.json()
    return [e["nummer"] for e in wert["eintraege"]], wert["naechste"], wert["weitere"]


def test_seiten(weg):
    assert seite(weg()) == ([1, 2, 3, 4], 4, False)
    assert seite(weg("?limit=2")) == ([1, 2], 2, True)
    assert seite(weg("?since=2&limit=2")) == ([3, 4], 4, False)
    assert seite(weg("?since=4")) == ([], 4, False)
    assert seite(weg("?since=99")) == ([], 99, False)
    assert seite(weg("?since=9223372036854775807&limit=500")) == ([], 9223372036854775807, False)


@pytest.mark.parametrize("pfad, tabelle, letzte, zeile", WEGE, ids=[w[0] for w in WEGE])
def test_stand_wird_vor_den_tabellen_gelesen(welt, pfad, tabelle, letzte, zeile):
    """Was die Pipeline während der Anfrage freigibt, kommt erst bei der nächsten."""
    welt.tabellen.schreibe("probe-a", tabelle, zeile(1), zeile(2))
    welt.stand(**{letzte: 1})
    welt.tabellen.vor_jedem_lesen = lambda _: welt.stand(**{letzte: 2})
    assert seite(welt.api().get(f"/v1/{pfad}")) == ([1], 1, False)


def test_geloeschtes_und_daten_als_objekt(weg):
    eintraege = weg().json()["eintraege"]
    assert eintraege[1]["geloescht"] is True and eintraege[1]["daten"] is None
    assert isinstance(eintraege[0]["daten"], dict)


@pytest.mark.parametrize("abfrage", [
    "?since=-1", "?since=x", "?since=", "?since=1.5", "?since=9223372036854775808", "?limit=0",
    "?limit=501", "?limit=%20", "?since=1_000", "?since=%D9%A1",
])
def test_ungueltig(weg, abfrage):
    antwort = weg(abfrage)
    assert antwort.status_code == 422 and antwort.json()["fehler"]["code"] == "anfrage_ungueltig"


def test_ohne_neues_keine_abfrage(welt, weg):
    welt.tabellen.gelesen.clear()
    assert seite(weg("?since=4")) == ([], 4, False)
    assert welt.tabellen.gelesen == []


def test_vorgabe_ist_hundert(welt):
    welt.tabellen.schreibe("probe-a", "rueckmeldungen", *[meldung(i) for i in range(1, 103)])
    welt.stand(letzte_rueckmeldung=102)
    assert seite(welt.api().get("/v1/results"))[1:] == (100, True)
