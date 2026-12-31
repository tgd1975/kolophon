"""Das Protokoll enthält weder Werte noch Köpfe noch Schlüssel."""
import logging

import pytest

import daten
from conftest import lege_bild_hoch, schliesse_ab, sende
from tabellendaten import fuelle


def alles(records):
    teile = []
    for r in records:
        teile += [r.getMessage(), repr(r.args), repr(r.__dict__)]
        if r.exc_info:
            teile.append(logging.Formatter().formatException(r.exc_info))
    return "\n".join(teile)


def eigene(records):
    # Der Test-Client selbst protokolliert die Adresse, das ist nicht der Server
    return [r for r in records if r.name.split(".")[0] not in ("httpx", "httpcore", "asyncio")]


def test_nichts_vertrauliches(welt, caplog):
    caplog.set_level(logging.DEBUG)
    api = welt.api()
    api.post("/v1/captures", json=daten.aufnahme(standort={"raum": "MARKE-raum", "kasten": "K01"}),
             headers={"Authorization": "Bearer MARKE-kopf", "User-Agent": "MARKE-agent"})
    api.post("/v1/captures", json=daten.aufnahme() | {"MARKE-feld": "MARKE-wert"})
    lege_bild_hoch(api)
    schliesse_ab(api)
    sende(api, daten.ereignis("angabe_korrigiert", exemplar=daten.kennung("e"), feld="titel",
                              wert="MARKE-titel"))
    sende(api, {"art": "MARKE-art"})
    api.get("/v1/captures/MARKE-pfad")
    api.get("/v1/results?since=MARKE-abfrage")
    api.get("/MARKE-unbekannt?q=MARKE-abfrage2")
    api.get("/v1/info", schluessel="MARKE-schluessel")
    fuelle(welt)
    api.get("/v1/verkauf/listen")
    text = alles(eigene(caplog.records))
    for geheim in ("MARKE", welt.schluessel["probe-a"], daten.GERAET, "Erfundener Titel",
                   daten.kennung("aufnahme"), daten.pruefsumme(daten.bild(1))):
        assert geheim not in text, geheim
    zeilen = [r.getMessage() for r in caplog.records if r.name == "kolophon_server"]
    assert any("POST /v1/captures 201" in z for z in zeilen)
    assert any("GET /v1/captures/{aufnahme} 404" in z for z in zeilen)


def test_unerwarteter_fehler_ohne_meldungstext(welt, caplog, monkeypatch):
    caplog.set_level(logging.DEBUG)

    def kaputt(*a, **k):
        raise ValueError("MARKE: " + welt.schluessel["probe-a"])

    monkeypatch.setattr(welt.speicher, "aufnahme", kaputt)
    antwort = welt.api().get(f"/v1/captures/{daten.kennung('x')}")
    vorgang = antwort.json()["fehler"]["details"]["vorgang"]
    text = alles(eigene(caplog.records))
    assert vorgang in text and "ValueError" in text and "test_protokoll.py" in text
    assert "MARKE" not in text and welt.schluessel["probe-a"] not in text


@pytest.mark.parametrize("fehler", [ConnectionError("MARKE"), OSError("MARKE")],
                         ids=["verbindung", "platte"])
def test_nicht_bereit_ohne_meldungstext(welt, caplog, monkeypatch, fehler):
    caplog.set_level(logging.DEBUG)
    welt.stand(letzte_rueckmeldung=1)  # es gäbe etwas zu lesen

    def weg(*a, **k):
        raise fehler

    monkeypatch.setattr(welt.tabellen, "lies", weg)
    assert welt.api().get("/v1/results").status_code == 503
    assert "MARKE" not in alles(eigene(caplog.records))
