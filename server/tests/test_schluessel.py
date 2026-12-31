"""Ein Schlüssel gilt für genau eine Sammlung, ein Gerät und lässt sich einzeln sperren."""
import hashlib
import re

import daten
from conftest import sende

from kolophon_server import verwaltung


def test_schluessel_ist_zufaellig_und_nur_sein_hash_gespeichert(welt):
    a = verwaltung.erzeuge_schluessel(welt.speicher, "probe-a", "eins", welt.nun)
    b = verwaltung.erzeuge_schluessel(welt.speicher, "probe-a", "zwei", welt.nun)
    assert a.klartext != b.klartext and a.id != b.id
    assert len(a.klartext) >= 22 and not re.fullmatch(r"[0-9a-f-]{36}", a.klartext)
    gespeichert = repr(welt.speicher.__dict__)
    assert a.klartext not in gespeichert
    assert hashlib.sha256(a.klartext.encode()).hexdigest() in gespeichert


def test_je_sammlung(welt):
    for sammlung in ("probe-a", "probe-b", "regal"):
        assert welt.api(sammlung).get("/v1/info").json()["sammlung"]["kennung"] == sammlung


def test_einzeln_sperren(welt):
    zweiter = verwaltung.erzeuge_schluessel(welt.speicher, "probe-a", "zweites Handy", welt.nun)
    erster = next(s for s in welt.speicher.schluessel_liste("probe-a") if s.name == "Testgerät")
    assert verwaltung.sperre_schluessel(welt.speicher, erster.id)
    assert welt.api().get("/v1/info").status_code == 401
    assert welt.api(schluessel=zweiter.klartext).get("/v1/info").status_code == 200
    assert welt.api("probe-b").get("/v1/info").status_code == 200
    assert not verwaltung.sperre_schluessel(welt.speicher, daten.kennung("gibtsnicht"))


def test_geraet_wird_beim_ersten_gebrauch_gebunden(welt):
    api = welt.api()
    assert api.post("/v1/captures", json=daten.aufnahme()).status_code == 201
    antwort = api.post("/v1/captures", json=daten.aufnahme("zweite", geraet=daten.ANDERES_GERAET))
    assert antwort.status_code == 403
    assert antwort.json()["fehler"]["code"] == "geraet_falsch"
    assert welt.speicher.aufnahme("probe-a", daten.kennung("zweite")) is None
    assert sende(api, daten.ereignis("status_geaendert", geraet=daten.ANDERES_GERAET,
                                     exemplar=daten.kennung("e"), status="spenden")
                 ) == [("abgelehnt", "geraet_falsch")]
    assert not welt.speicher.ereignisse("probe-a", ["status_geaendert"])


def test_bindung_auch_ueber_ereignisse(welt):
    api = welt.api()
    ereignis = daten.ereignis("status_geaendert", exemplar=daten.kennung("e"), status="spenden")
    assert sende(api, ereignis) == [("angenommen", None)]
    antwort = api.post("/v1/captures", json=daten.aufnahme(geraet=daten.ANDERES_GERAET))
    assert antwort.status_code == 403


def test_fremde_sammlung_bindet_das_geraet_nicht(welt):
    api = welt.api()
    falsch = daten.ereignis("status_geaendert", sammlung="probe-b", geraet=daten.ANDERES_GERAET,
                            exemplar=daten.kennung("e"), status="spenden")
    assert sende(api, falsch) == [("abgelehnt", "sammlung_falsch")]
    assert api.post("/v1/captures", json=daten.aufnahme()).status_code == 201
