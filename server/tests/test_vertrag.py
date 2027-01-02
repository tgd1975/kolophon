"""Alle Aufrufe des Vertrags gibt es, und auch Fehler haben immer seine Form."""
import pytest

import daten
from pruefer import Api, aufrufe, pruefe_fehler

from kolophon_server.app import create_app
from kolophon_server.einstellungen import Einstellungen

VERKAUF = ["/v1/verkauf/vorschlaege", "/v1/verkauf/listen", "/v1/verkauf/besondere",
           "/v1/verkauf/kennzahlen"]


def pfad(vorlage):
    return vorlage.replace("{aufnahme}", daten.kennung("x")).replace(
        "{bild}", daten.kennung("y")).replace("{hash}", "0" * 64)


def test_alle_aufrufe_sind_vorhanden(welt):
    # FastAPI hält eingebundene Router zusammen; die eigene Beschreibung nennt alle Aufrufe
    angeboten = {
        (methode.upper(), weg)
        for weg, aufruf in welt.app.openapi()["paths"].items() for methode in aufruf
    }
    assert angeboten == set(aufrufe())


@pytest.mark.parametrize("methode, vorlage", aufrufe())
def test_ohne_gueltigen_schluessel_nur_401(welt, methode, vorlage):
    api = welt.api()
    echt = welt.schluessel["probe-a"]
    for schluessel in (None, "", "falsch", echt + "x", echt.swapcase(), "ü".encode()):
        antwort = api(methode, pfad(vorlage), schluessel=schluessel)
        assert antwort.status_code == 401
        assert pruefe_fehler(antwort)["code"] == "nicht_angemeldet"


@pytest.mark.parametrize("methode, weg, status", [
    ("GET", "/", 404), ("GET", "/v1", 404), ("GET", "/v2/info", 404), ("GET", "/docs", 404),
    ("GET", "/openapi.json", 404), ("GET", "/v1/info/", 404), ("GET", "/api/v1/info", 404),
    ("DELETE", "/v1/info", 405), ("GET", "/v1/captures", 405), ("OPTIONS", "/v1/events", 405),
])
def test_unbekanntes_hat_die_form_des_vertrags(api, methode, weg, status):
    antwort = api.client.request(methode, weg, follow_redirects=False)
    assert antwort.status_code == status
    if methode != "HEAD":
        pruefe_fehler(antwort)


def test_head_braucht_den_schluessel_wie_get(api):
    assert api.client.head("/v1/info").status_code == 401


def test_info(welt):
    info = welt.api().get("/v1/info").json()
    assert info["sammlung"] == {
        "kennung": "probe-a", "name": "Sammlung probe-a", "zweck": "aufloesen"}
    assert info["backend"] == "lokal" and info["api"] == "v1"
    assert info["datenbestand"] == daten.kennung("probe-a")
    assert info["stand"] == "2030-01-01T11:00:00Z"
    assert info["grenzen"] == {"bild_bytes": 20_000, "bild_pixel": 1_000_000,
                               "bilder_je_aufnahme": 5, "json_bytes": 20_000}
    assert set(info["faehigkeiten"]) == {
        "captures", "results", "changes", "events", "images", "shelves", "verkauf"}
    assert "verkauf" not in welt.api("regal").get("/v1/info").json()["faehigkeiten"]


def test_vorsatz_vor_dem_pfad(welt):
    welt.dienste.einstellungen = Einstellungen(basispfad="/api")
    api = Api(create_app(welt.dienste, anmeldung="geraeteschluessel"))
    kopf = {"X-Kolophon-Geraet": welt.schluessel["probe-a"]}
    assert api.client.get("/api/v1/info", headers=kopf).status_code == 200
    assert api.client.get("/v1/info", headers=kopf).status_code == 404


@pytest.mark.parametrize("weg", ["/v1/info", "/v1/results", "/v1/changes", *VERKAUF])
@pytest.mark.parametrize("inhalt", [None, "kaputt", '{"stand": null}'])
def test_ohne_stand_der_pipeline_nicht_bereit(welt, weg, inhalt):
    datei = welt.ordner() / "stand.json"
    datei.unlink() if inhalt is None else datei.write_text(inhalt)
    antwort = welt.api().get(weg)
    assert antwort.status_code == 503
    assert pruefe_fehler(antwort)["code"] == "nicht_bereit"


@pytest.mark.parametrize("weg", ["/v1/results", "/v1/changes", *VERKAUF])
def test_tabellen_nicht_erreichbar(welt, weg, monkeypatch):
    welt.stand(letzte_rueckmeldung=1, letzte_aenderung=1)  # es gäbe etwas zu lesen

    def weg_damit(*a, **k):
        raise ConnectionError("Spark ist weg")

    monkeypatch.setattr(welt.tabellen, "lies", weg_damit)
    antwort = welt.api().get(weg)
    assert antwort.status_code == 503
    assert pruefe_fehler(antwort)["code"] == "nicht_bereit"


def test_unerwarteter_fehler(welt, monkeypatch):
    def kaputt(*a, **k):
        raise RuntimeError("Inhalt, der niemanden etwas angeht")

    monkeypatch.setattr(welt.speicher, "aufnahme", kaputt)
    antwort = welt.api().get(f"/v1/captures/{daten.kennung('x')}")
    assert antwort.status_code == 500
    fehler = pruefe_fehler(antwort)
    assert fehler["code"] == "intern" and fehler["details"]["vorgang"]
    assert "niemanden" not in antwort.text


@pytest.mark.parametrize("koerper", [
    b"", b"{", b"null", b"[]", b'"x"', b"\xff\xfe", b'{"ereignisse": NaN}',
    b"[" * 5000 + b"]" * 5000, b'{"ereignisse": [' + b"[" * 50 + b"]" * 50 + b"]}",
    b'{"ereignisse": [' + b"9" * 5000 + b"]}",
], ids=["leer", "offen", "null", "liste", "text", "kein-utf8", "nan", "tief", "tief-innen", "zahl"])
@pytest.mark.parametrize("weg", ["/v1/captures", "/v1/events"])
def test_unlesbare_koerper(api, weg, koerper):
    antwort = api.post(weg, content=koerper)
    assert antwort.status_code == 422, antwort.text
    assert pruefe_fehler(antwort)["code"] == "anfrage_ungueltig"
