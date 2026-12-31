"""Was von außen schiefgeht: Verbindungen, die abbrechen, und ein Speicher, der fehlt."""
import asyncio
import logging
import threading
from dataclasses import replace

import psycopg
import pytest

import asgi
import daten
from conftest import lege_bild_hoch

from kolophon_server import aufnahmen
from kolophon_server.app import create_app


def pfad(name="bild1"):
    return f"/v1/captures/{daten.kennung('aufnahme')}/bilder/{daten.kennung(name)}"


def test_ohne_postgresql_kommt_503(welt, api, monkeypatch, caplog):
    def weg(_):
        raise psycopg.OperationalError("connection to server at geheim-host failed")

    monkeypatch.setattr(welt.speicher, "schluessel_nach_hash", weg)
    with caplog.at_level(logging.INFO, logger="kolophon_server"):
        antwort = api.get("/v1/info")
    assert antwort.status_code == 503 and antwort.json()["fehler"]["code"] == "nicht_bereit"
    assert "nicht bereit" in caplog.text and "geheim-host" not in caplog.text


def test_abbruch_mitten_im_upload(welt, api, caplog):
    assert api.post("/v1/captures", json=daten.aufnahme()).status_code == 201
    inhalt = daten.bild(1)
    teile = iter([{"type": "http.request", "body": inhalt[:20], "more_body": True},
                  {"type": "http.disconnect"}])

    async def receive():
        return next(teile)

    with caplog.at_level(logging.INFO, logger="kolophon_server"):
        status = asyncio.run(asgi.put(welt.app, pfad(), receive, schluessel=api.schluessel,
                                      summe=daten.pruefsumme(inhalt)))
    assert status is None
    assert welt.speicher.bilder("probe-a", daten.kennung("aufnahme")) == []
    assert list((welt.ordner() / "bilder").iterdir()) == []
    assert not [z for z in caplog.records if z.levelno >= logging.WARNING]
    assert "abgebrochen" in caplog.text


def test_nur_so_viele_bilder_zugleich_im_speicher(welt, api, monkeypatch):
    welt.dienste.einstellungen = replace(welt.dienste.einstellungen, bilder_gleichzeitig=2)
    app = create_app(welt.dienste, anmeldung="geraeteschluessel")
    assert api.post("/v1/captures", json=daten.aufnahme()).status_code == 201
    frei = threading.Event()
    echt = aufnahmen.speichere_bild

    def langsam(*argumente):
        frei.wait(5)
        return echt(*argumente)

    monkeypatch.setattr(aufnahmen, "speichere_bild", langsam)
    gelesen = []

    def koerper(nummer):
        async def receive():
            gelesen.append(nummer)
            return {"type": "http.request", "body": daten.bild(nummer), "more_body": False}

        return receive

    async def alle():
        laeufe = [asyncio.create_task(asgi.put(
            app, pfad(f"bild{n}"), koerper(n), schluessel=api.schluessel,
            summe=daten.pruefsumme(daten.bild(n)))) for n in range(1, 5)]
        await asyncio.sleep(0.3)
        vorher = len(gelesen)
        frei.set()
        return vorher, await asyncio.gather(*laeufe)

    vorher, status = asyncio.run(alle())
    assert vorher == 2, "weitere warten, ohne ihren Körper zu lesen"
    assert status == [201] * 4
