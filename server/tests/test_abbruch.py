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


# --- Sehr langsame Uploads ---

def app_mit(welt, **werte):
    welt.dienste.einstellungen = replace(welt.dienste.einstellungen, **werte)
    return create_app(welt.dienste, anmeldung="geraeteschluessel")


def tropfen(inhalt: bytes, pause: float):
    """Ein Client, der alle `pause` Sekunden ein Byte schickt; None: nach dem ersten keines mehr."""
    gesendet = []

    async def receive():
        if gesendet:
            await asyncio.sleep(3600 if pause is None else pause)
        gesendet.append(1)
        # Der Körper endet nie: Sonst wäre ein kurzer vor der Frist ganz da
        stueck = inhalt[len(gesendet) - 1:len(gesendet)] or b"x"
        return {"type": "http.request", "body": stueck, "more_body": True}

    return receive


def ganz(inhalt: bytes):
    async def receive():
        return {"type": "http.request", "body": inhalt, "more_body": False}

    return receive


def hochladen(app, api, nummer, receive):
    return asgi.put(app, pfad(f"bild{nummer}"), receive, schluessel=api.schluessel,
                    summe=daten.pruefsumme(daten.bild(nummer)))


@pytest.mark.parametrize("pause, werte", [
    (None, {"upload_stueck_sekunden": 0.3}),  # nach dem ersten Stück kommt nichts mehr
    (0.05, {"upload_stueck_sekunden": 5, "upload_sekunden": 0.5}),  # tropft ewig
], ids=["steht", "tropft"])
def test_zu_langsamer_upload_endet_mit_503(welt, api, pause, werte):
    app = app_mit(welt, **werte)
    assert api.post("/v1/captures", json=daten.aufnahme()).status_code == 201

    async def lauf():
        return await asyncio.wait_for(hochladen(app, api, 1, tropfen(daten.bild(1), pause)), 10)

    assert asyncio.run(lauf()) == 503
    assert welt.speicher.bilder("probe-a", daten.kennung("aufnahme")) == []


def test_vier_haengende_uploads_sperren_die_anderen_nicht_auf_dauer(welt, api):
    app = app_mit(welt, bilder_gleichzeitig=4, upload_stueck_sekunden=0.3)
    assert api.post("/v1/captures", json=daten.aufnahme()).status_code == 201

    async def alle():
        haengen = [asyncio.create_task(hochladen(app, api, n, tropfen(daten.bild(n), None)))
                   for n in range(1, 5)]
        await asyncio.sleep(0.1)  # alle vier Plätze sind belegt
        fuenfter = await asyncio.wait_for(hochladen(app, api, 5, ganz(daten.bild(5))), 10)
        return fuenfter, await asyncio.gather(*haengen)

    fuenfter, haengen = asyncio.run(alle())
    assert fuenfter == 201 and haengen == [503] * 4


@pytest.mark.parametrize("weg", ["/v1/captures", "/v1/events"])
def test_auch_ein_haengender_json_koerper_endet(welt, api, weg):
    app = app_mit(welt, upload_stueck_sekunden=0.3)

    async def lauf():
        status = []
        scope = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
            "scheme": "http", "path": weg, "raw_path": weg.encode(), "query_string": b"",
            "root_path": "", "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 80),
            "headers": [(b"x-kolophon-geraet", api.schluessel.encode())],
        }

        async def send(nachricht):
            if nachricht["type"] == "http.response.start":
                status.append(nachricht["status"])

        await asyncio.wait_for(app(scope, tropfen(b"{}", None), send), 10)
        return status

    assert asyncio.run(lauf()) == [503]
