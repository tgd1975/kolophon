"""Zwei Sammlungen gegen jeden Aufruf: Was der anderen gehört, gibt es nicht."""
import pytest

import daten
from conftest import lege_bild_hoch, schliesse_ab, sende
from pruefer import aufrufe
from tabellendaten import fuelle

AUFNAHME = daten.kennung("aufnahme")


@pytest.fixture
def a(welt):
    """probe-a mit allem, was es gibt. probe-b ist leer."""
    api = welt.api()
    assert api.post("/v1/captures", json=daten.aufnahme()).status_code == 201
    assert lege_bild_hoch(api).status_code == 201
    assert schliesse_ab(api).status_code == 200
    fuelle(welt)
    return api


def leer(antwort, *felder):
    assert antwort.status_code == 200, antwort.text
    for feld in felder:
        assert antwort.json()[feld] == []


def anlegen(welt, b):
    antwort = b.post("/v1/captures", json=daten.aufnahme(geraet=daten.ANDERES_GERAET))
    assert antwort.status_code == 404
    assert welt.speicher.aufnahme("probe-b", AUFNAHME) is None


def stand(welt, b):
    assert b.get(f"/v1/captures/{AUFNAHME}").status_code == 404


def hochladen(welt, b):
    assert lege_bild_hoch(b).status_code == 404
    assert lege_bild_hoch(b, 2).status_code == 404


def abschliessen(welt, b):
    assert schliesse_ab(b).status_code == 404


def bild(welt, b):
    for groesse in ("original", "gross", "klein"):
        antwort = b.get(f"/v1/images/{daten.pruefsumme(daten.bild(1))}?groesse={groesse}")
        assert antwort.status_code == 404


def ereignisse(welt, b):
    ereignis = daten.ereignis("status_geaendert", exemplar=daten.kennung("e1"), status="spenden")
    assert sende(b, ereignis) == [("abgelehnt", "sammlung_falsch")]
    # Ein Exemplar der anderen Sammlung ist für diesen Schlüssel nur unbekannt: offenes Ziel,
    # ohne jede Auskunft über die Sperre dort
    gesperrt = daten.ereignis("paket_zugeordnet", sammlung="probe-b",
                              exemplar=daten.kennung("gesperrt"), paket="P1")
    assert sende(b, gesperrt) == [("angenommen", None)]
    assert not welt.speicher.ereignisse("probe-a", ["paket_zugeordnet", "status_geaendert"])


def regale(welt, b):
    ereignis = daten.regal_beschrieben(daten.kennung("regal"))
    assert sende(welt.api("probe-a"), ereignis) == [("angenommen", None)]
    leer(b.get("/v1/shelves"), "regale")


def info(welt, b):
    antwort = b.get("/v1/info").json()
    assert antwort["sammlung"]["kennung"] == "probe-b" and antwort["letzte_aenderung"] == 0


PRUEFUNGEN = {
    ("GET", "/v1/info"): info,
    ("GET", "/v1/shelves"): regale,
    ("POST", "/v1/captures"): anlegen,
    ("GET", "/v1/captures/{aufnahme}"): stand,
    ("PUT", "/v1/captures/{aufnahme}/bilder/{bild}"): hochladen,
    ("POST", "/v1/captures/{aufnahme}/abschluss"): abschliessen,
    ("GET", "/v1/images/{hash}"): bild,
    ("POST", "/v1/events"): ereignisse,
    ("GET", "/v1/results"): lambda welt, b: leer(b.get("/v1/results"), "eintraege"),
    ("GET", "/v1/changes"): lambda welt, b: leer(b.get("/v1/changes"), "eintraege"),
    ("GET", "/v1/verkauf/vorschlaege"):
        lambda welt, b: leer(b.get("/v1/verkauf/vorschlaege"), "eintraege"),
    ("GET", "/v1/verkauf/listen"): lambda welt, b: leer(b.get("/v1/verkauf/listen"), "listen"),
    ("GET", "/v1/verkauf/besondere"):
        lambda welt, b: leer(b.get("/v1/verkauf/besondere"), "buecher"),
    ("GET", "/v1/verkauf/kennzahlen"): lambda welt, b: leer(
        b.get("/v1/verkauf/kennzahlen"), "uebrig_je_kasten", "je_schritt", "besondere"),
}


def test_jeder_aufruf_ist_geprueft():
    assert set(PRUEFUNGEN) == set(aufrufe())


@pytest.mark.parametrize("aufruf", sorted(PRUEFUNGEN))
def test_fremdes_gibt_es_nicht(welt, a, aufruf):
    PRUEFUNGEN[aufruf](welt, welt.api("probe-b"))


def test_die_eigene_sammlung_sieht_ihre_daten(welt, a):
    assert a.get(f"/v1/captures/{AUFNAHME}").status_code == 200
    assert a.get(f"/v1/images/{daten.pruefsumme(daten.bild(1))}?groesse=original").status_code == 200
    for weg, feld in (("results", "eintraege"), ("changes", "eintraege"),
                      ("verkauf/vorschlaege", "eintraege"), ("verkauf/listen", "listen"),
                      ("verkauf/besondere", "buecher"), ("verkauf/kennzahlen", "je_schritt")):
        assert a.get(f"/v1/{weg}").json()[feld], weg


def test_gleiche_kennungen_in_zwei_sammlungen_sind_unabhaengig(welt, a):
    b = welt.api("probe-b")
    koerper = daten.aufnahme(sammlung="probe-b", geraet=daten.ANDERES_GERAET)
    assert b.post("/v1/captures", json=koerper).status_code == 201
    assert b.get(f"/v1/captures/{AUFNAHME}").json()["bilder"] == []


@pytest.mark.parametrize("weg", ["vorschlaege", "listen", "besondere", "kennzahlen"])
def test_bibliothek_hat_keinen_verkauf(welt, weg):
    antwort = welt.api("regal").get(f"/v1/verkauf/{weg}")
    assert antwort.status_code == 404
    assert antwort.json()["fehler"]["code"] == "nicht_verfuegbar"
    assert not welt.tabellen.gelesen
