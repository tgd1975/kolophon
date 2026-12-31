"""Uploads: Prüfsumme, Typ, Grenzen, keine Ortsdaten. Auslieferung nur per Prüfsumme."""
import asyncio

import pytest

import daten
from bildbau import jpeg, png, tiff, webp
from conftest import lege_bild_hoch

from kolophon_server.eingabe import lies_koerper
from kolophon_server.einstellungen import Einstellungen
from kolophon_server.fehler import Fehler

AUFNAHME = daten.kennung("aufnahme")


@pytest.fixture
def angelegt(api):
    assert api.post("/v1/captures", json=daten.aufnahme()).status_code == 201
    return api


def gespeichert(welt):
    return [p for p in (welt.ordner() / "bilder").rglob("*") if p.is_file()]


@pytest.mark.parametrize("inhalt, status, code", [
    (b"GIF89a-kein-Bild", 415, "typ_nicht_unterstuetzt"),
    (b"", 415, "typ_nicht_unterstuetzt"),
    (jpeg(exif=tiff(gps=[1, 2])), 422, "ortsdaten_enthalten"),
    (jpeg(2000, 2000), 413, "zu_gross"),
    (jpeg(fuellung=b"\x00" * 30_000), 413, "zu_gross"),
], ids=["gif", "leer", "gps", "pixel", "bytes"])
def test_abgelehnte_bilder_werden_nicht_gespeichert(welt, angelegt, inhalt, status, code):
    antwort = lege_bild_hoch(angelegt, inhalt=inhalt)
    assert antwort.status_code == status, antwort.text
    assert antwort.json()["fehler"]["code"] == code
    assert gespeichert(welt) == [] and welt.speicher.bilder("probe-a", AUFNAHME) == []


def test_pruefsumme(welt, angelegt):
    antwort = lege_bild_hoch(angelegt, summe="0" * 64)
    assert antwort.status_code == 422
    assert antwort.json()["fehler"]["code"] == "pruefsumme_falsch"
    assert gespeichert(welt) == []
    for summe in ("x", daten.pruefsumme(daten.bild(1)).upper()):
        antwort = lege_bild_hoch(angelegt, summe=summe)
        assert antwort.json()["fehler"]["code"] == "anfrage_ungueltig"
    pfad = f"/v1/captures/{AUFNAHME}/bilder/{daten.kennung('b')}"
    assert angelegt.put(pfad, content=daten.bild(1)).json()["fehler"]["code"] == "anfrage_ungueltig"
    antwort = angelegt.put(f"/v1/captures/{AUFNAHME}/bilder/kaputt", content=daten.bild(1),
                           headers={"X-Kolophon-SHA256": daten.pruefsumme(daten.bild(1))})
    assert antwort.status_code == 422


def test_typ_aus_den_bytes_nicht_aus_dem_kopf(welt, angelegt):
    assert lege_bild_hoch(angelegt, 1, inhalt=png()).status_code == 201
    assert lege_bild_hoch(angelegt, 2, inhalt=webp()).status_code == 201
    assert sorted(p.suffix for p in gespeichert(welt)) == [".png", ".webp"]


def test_bilder_je_aufnahme(angelegt):
    for nummer in range(5):
        assert lege_bild_hoch(angelegt, nummer).status_code == 201
    antwort = lege_bild_hoch(angelegt, 5)
    assert antwort.status_code == 413 and antwort.json()["fehler"]["code"] == "zu_gross"
    assert lege_bild_hoch(angelegt, 0).status_code == 200


def test_json_zu_gross(api):
    antwort = api.post("/v1/captures", content=b'{"x": "' + b"x" * 30_000 + b'"}')
    assert antwort.status_code == 413 and antwort.json()["fehler"]["code"] == "zu_gross"


class Strom:
    """Eine Anfrage, deren Körper in Stücken kommt, mit Zähler."""

    def __init__(self, stuecke, laenge=None):
        self.headers = {} if laenge is None else {"content-length": str(laenge)}
        self.stuecke, self.gelesen = stuecke, 0

    async def stream(self):
        for _ in range(self.stuecke):
            self.gelesen += 1
            yield b"x" * 100


@pytest.mark.parametrize("laenge, gelesen", [(100_000, 0), (None, 11)])
def test_abbruch_schon_beim_lesen(laenge, gelesen):
    strom = Strom(1000, laenge)
    with pytest.raises(Fehler) as fehler:
        asyncio.run(lies_koerper(strom, 1000, Einstellungen()))
    assert fehler.value.code == "zu_gross" and strom.gelesen == gelesen


def test_luegende_laenge_hilft_nicht():
    strom = Strom(1000, 10)
    with pytest.raises(Fehler):
        asyncio.run(lies_koerper(strom, 1000, Einstellungen()))
    assert strom.gelesen == 11


def test_auslieferung(welt, angelegt):
    lege_bild_hoch(angelegt, inhalt=png())
    summe = daten.pruefsumme(png())
    antwort = angelegt.get(f"/v1/images/{summe}?groesse=original")
    assert antwort.status_code == 200 and antwort.content == png()
    assert antwort.headers["content-type"] == "image/png"
    assert antwort.headers["x-content-type-options"] == "nosniff"
    # klein und gross schreibt die Pipeline; ohne Angabe ist gross gemeint
    assert angelegt.get(f"/v1/images/{summe}").status_code == 404
    for groesse in ("klein", "gross"):
        ordner = welt.ordner() / "bilder" / groesse
        ordner.mkdir(parents=True, exist_ok=True)
        (ordner / f"{summe}.jpg").write_bytes(jpeg(10, 10) + groesse.encode())
    for weg, inhalt in (("", b"gross"), ("?groesse=gross", b"gross"), ("?groesse=klein", b"klein")):
        antwort = angelegt.get(f"/v1/images/{summe}{weg}")
        assert antwort.content.endswith(inhalt) and antwort.headers["content-type"] == "image/jpeg"


@pytest.mark.parametrize("weg", [
    "0" * 64, "x", "A" * 64, "0" * 63, "..%2f..%2fstand.json", "%2e%2e",
    "{summe}?groesse=riesig", "{summe}?groesse=", "{summe}?groesse=..%2Fklein", "{summe}%0A",
])
def test_missgebildetes_ist_unbekannt(angelegt, weg):
    lege_bild_hoch(angelegt)
    antwort = angelegt.get("/v1/images/" + weg.replace("{summe}", daten.pruefsumme(daten.bild(1))))
    assert antwort.status_code == 404 and antwort.json()["fehler"]["code"] == "nicht_gefunden"
