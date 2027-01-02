"""Ein Durchlauf gegen PostgreSQL und Spark aus lokal/, mit dem echt gestarteten Server.

Die Tabellen füllt der Test, wie es die Pipeline täte. Alles Erfundene liegt in einem eigenen
Schema je Lauf und wird danach entfernt.
"""
import json
import os
import socket
import subprocess
import sys
import time
import uuid
from datetime import datetime

import httpx
import kolophon_contracts as vertrag
import pytest

import daten
from tabellendaten import aenderung, grund, listeneintrag, meldung, verkauf

from kolophon_server.tabellen.spark import TabellenInSpark

pytestmark = pytest.mark.dienste

ZEITZONE = "Pacific/Chatham"  # Zeiten dürfen nicht von der Zone des Rechners abhängen
PIPELINE = """
import json, pathlib, sys
ordner = pathlib.Path(sys.argv[1]) / sys.argv[2]
(ordner / "stand.json").write_text(json.dumps({
    "datenbestand": "00000000-0000-4000-8000-000000000001", "stand": "2030-01-01T11:00:00Z",
    "letzte_aenderung": 1, "letzte_rueckmeldung": 1}))
"""
E_FREI, E_GESPERRT = daten.kennung("e1"), daten.kennung("gesperrt")
FRUEHER = "2020-01-01T10:00:00Z"  # der gestartete Server hat die echte Uhr


class Welt:
    def __init__(self, ordner, spark, umgebung):
        self.sammlung = f"t-{uuid.uuid4().hex[:10]}"
        self.schema = self.sammlung.replace("-", "_")
        self.tabellen = spark
        self.bilder = ordner / "bilder"
        self.umgebung = os.environ | {
            "KOLOPHON_BILDER": str(self.bilder), "TZ": ZEITZONE,
            "PGOPTIONS": f"-csearch_path={self.schema}",
        }
        befehl = [sys.executable, "-c", PIPELINE, "{wurzel}", "{schema}"]
        (ordner / "server.toml").write_text(f"[pipeline]\nbefehl = {json.dumps(befehl)}\n")
        (ordner / "grenzen.toml").write_text(
            "bild_bytes = 20000\nbild_pixel = 1000000\nbilder_je_aufnahme = 5\n"
            "json_bytes = 20000\n")
        self.optionen = ["--konfig", str(ordner / "server.toml"),
                         "--grenzen", str(ordner / "grenzen.toml")]

    def befehl(self, *argumente):
        return [sys.executable, "-m", "kolophon_server.cli", *self.optionen, *argumente]

    def rufe(self, *argumente):
        lauf = subprocess.run(self.befehl(*argumente), env=self.umgebung, capture_output=True,
                              text=True, timeout=120)
        assert lauf.returncode == 0, lauf.stderr
        return lauf.stdout

    def schreibe(self, tabelle, *zeilen):
        """Wie die Pipeline: Zeilen an die Delta-Tabelle anhängen."""
        spalten = vertrag.tabelle(tabelle)["spalten"]
        fertig = []
        for werte in zeilen:
            zeile = {s["name"]: [] if s["typ"] == "ARRAY<STRING>" else None for s in spalten}
            zeile.update(werte)
            vertrag.pruefe(f"tabellen/{tabelle}", zeile)
            fertig.append(tuple(
                datetime.fromisoformat(zeile[s["name"]])
                if s["typ"] == "TIMESTAMP" and zeile[s["name"]] else zeile[s["name"]]
                for s in spalten))
        schema = ", ".join(f"`{s['name']}` {s['typ']}" for s in spalten)
        self.tabellen.sitzung().createDataFrame(fertig, schema).write.mode("append").saveAsTable(
            self.tabellen.name(self.sammlung, tabelle))

    def sql(self, text):
        return self.tabellen.sitzung().sql(text).collect()

    def lege_tabelle_an(self, tabelle):
        spalten = ", ".join(f"`{s['name']}` {s['typ']}"
                            for s in vertrag.tabelle(tabelle)["spalten"])
        self.sql(f"CREATE TABLE {self.tabellen.name(self.sammlung, tabelle)} ({spalten}) "
                 "USING DELTA")


@pytest.fixture(scope="module")
def spark(dienste):
    """Eine Sitzung für das ganze Modul."""
    anschluss = TabellenInSpark(os.environ["KOLOPHON_KATALOG"])
    yield anschluss
    anschluss.sitzung().stop()


@pytest.fixture(scope="module")
def welt(tmp_path_factory, spark, dienste):
    import psycopg

    welt = Welt(tmp_path_factory.mktemp("dienste"), spark, dienste)
    katalog_schema = f"`{spark.katalog}`.`{welt.schema}`"
    with psycopg.connect(autocommit=True) as db:
        db.execute(f"CREATE SCHEMA {welt.schema}")
    try:
        welt.sql(f"CREATE SCHEMA {katalog_schema}")
        for tabelle in ("verarbeitet", "verkauf", "isbn_listen", "besondere", "kennzahlen",
                        "rueckmeldungen", "aenderungen"):
            welt.lege_tabelle_an(tabelle)
        welt.schreibe("verkauf", verkauf("e1", ruecken_sha256="a" * 64), verkauf(
            "gesperrt", zurueckgehalten=True, weg=None, status="zurueckgehalten", position=2))
        welt.schreibe("isbn_listen", listeneintrag("e1"), listeneintrag("gesperrt", platz=2))
        welt.schreibe("besondere", grund("gesperrt"))
        welt.schreibe("kennzahlen", {"kennzahl": "je_schritt", "gruppe": "erfasst", "wert": 2.0})
        welt.schreibe("rueckmeldungen", meldung(1), meldung(2))
        welt.schreibe("aenderungen", aenderung(1))
        yield welt
    finally:
        welt.sql(f"DROP SCHEMA IF EXISTS {katalog_schema} CASCADE")
        with psycopg.connect(autocommit=True) as db:
            db.execute(f"DROP SCHEMA {welt.schema} CASCADE")


def freier_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server(welt, tmp_path_factory):
    """Migriert, angelegt und gestartet nur über die Befehlszeile."""
    welt.rufe("migrieren")
    assert "Nichts zu tun" in welt.rufe("migrieren")
    welt.rufe("sammlung-anlegen", welt.sammlung, "--name", "Probe", "--zweck", "aufloesen")
    aus = welt.rufe("schluessel-erzeugen", welt.sammlung, "--name", "Testgerät")
    klartext = aus.strip().splitlines()[-1].split(": ", 1)[1]

    port = freier_port()
    protokoll = tmp_path_factory.mktemp("protokoll") / "server.log"
    with open(protokoll, "wb") as ziel:
        prozess = subprocess.Popen(
            welt.befehl("start", "--anmeldung", "geraeteschluessel", "--port", str(port)),
            env=welt.umgebung, stdout=ziel, stderr=ziel)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=60,
                          headers={"X-Kolophon-Geraet": klartext}) as client:
            for _ in range(300):
                assert prozess.poll() is None, protokoll.read_text()
                try:
                    if client.get("/v1/info").status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                time.sleep(0.1)
            client.protokoll, client.klartext = protokoll, klartext
            yield client
    finally:
        prozess.terminate()  # nur den selbst gestarteten
        prozess.wait(30)


def hole(client, weg, schema):
    antwort = client.get(weg)
    assert antwort.status_code == 200, antwort.text + client.protokoll.read_text()
    vertrag.pruefe(f"api/{schema}", antwort.json())
    return antwort.json()


def in_listen(client):
    listen = hole(client, "/v1/verkauf/listen", "IsbnListen")["listen"]
    return [e["exemplar"] for liste in listen for e in liste["eintraege"]]


def test_lesen_aus_den_tabellen(welt, server):
    assert in_listen(server) == [E_FREI]
    erste = hole(server, "/v1/verkauf/vorschlaege?limit=1", "VerkaufsVorschlaege")
    zweite = hole(server, f"/v1/verkauf/vorschlaege?limit=1&ab={erste['weiter']}",
                  "VerkaufsVorschlaege")
    assert [v["exemplar"] for v in erste["eintraege"] + zweite["eintraege"]] == [
        E_FREI, E_GESPERRT]
    assert erste["eintraege"][0]["autoren"] == ["Autorin Erfunden"]
    assert zweite["eintraege"][0]["weg"] is None
    [buch] = hole(server, "/v1/verkauf/besondere", "Besondere")["buecher"]
    assert buch["exemplar"] == E_GESPERRT
    kennzahlen = hole(server, "/v1/verkauf/kennzahlen", "Kennzahlen")
    assert kennzahlen["je_schritt"] == [{"schritt": "erfasst", "anzahl": 2}]
    meldungen = hole(server, "/v1/results?limit=1", "Rueckmeldungen")
    # Nummer 2 liegt über dem Stand; die Zeit kommt trotz fremder Zeitzone unverändert an
    assert [e["nummer"] for e in meldungen["eintraege"]] == [1] and not meldungen["weitere"]
    assert meldungen["eintraege"][0]["zeitpunkt"] == daten.ZEIT
    assert len(hole(server, "/v1/changes", "Aenderungen")["eintraege"]) == 1


def test_aufnahme_bis_zur_abschlussdatei(welt, server):
    bild, nummer = daten.bild(1), daten.kennung("aufnahme")
    koerper = daten.aufnahme(sammlung=welt.sammlung, begonnen=FRUEHER)
    assert server.post("/v1/captures", json=koerper).status_code == 201
    pfad = f"/v1/captures/{nummer}/bilder/{daten.kennung('bild1')}"
    kopf = {"Content-Type": "image/jpeg", "X-Kolophon-SHA256": daten.pruefsumme(bild)}
    assert server.put(pfad, content=bild, headers=kopf).status_code == 201
    assert server.put(pfad, content=bild, headers=kopf).status_code == 200
    eingang = welt.bilder / welt.schema / "eingang"
    assert list(eingang.iterdir()) == []
    for _ in range(2):
        abschluss = daten.abschluss(daten.angabe(aufgenommen=FRUEHER), abgeschlossen=FRUEHER)
        antwort = server.post(f"/v1/captures/{nummer}/abschluss", json=abschluss)
        assert antwort.status_code == 200, antwort.text
    [datei] = eingang.iterdir()
    vertrag.pruefe("ablage/abschluss", json.loads(datei.read_text()))
    ausgeliefert = server.get(f"/v1/images/{daten.pruefsumme(bild)}?groesse=original")
    assert ausgeliefert.content == bild
    assert ausgeliefert.headers["x-content-type-options"] == "nosniff"


def test_ereignisse_und_sperre(welt, server):
    def sende(art, **werte):
        ereignis = daten.ereignis(art, sammlung=welt.sammlung, zeitpunkt=FRUEHER, **werte)
        antwort = server.post("/v1/events", json={"ereignisse": [ereignis]})
        assert antwort.status_code == 200, antwort.text
        [e] = antwort.json()["ergebnisse"]
        return ereignis, (e["ergebnis"], e["grund"])

    assert sende("paket_zugeordnet", exemplar=E_GESPERRT, paket="P1")[1] == (
        "abgelehnt", "vorgemerkt")
    vormerkung, ergebnis = sende("vorgemerkt", exemplar=E_FREI, art_des_werts="selten",
                                 grund=None)
    assert ergebnis == ("angenommen", None)
    assert in_listen(server) == []
    welt.schreibe("verarbeitet", {"ereignis": vormerkung["kennung"]})
    assert in_listen(server) == [E_FREI]  # nun gilt, was in verkauf steht


def test_regalplan(welt, server):
    umriss = {"foto": "a" * 64, "x": 0.1, "y": 0.2, "breite": 0.7, "hoehe": 0.3}
    regal = daten.regal_beschrieben(
        daten.kennung("regal"), daten.regal_kasten() | {"umriss": umriss},
        sammlung=welt.sammlung, zeitpunkt=FRUEHER)
    antwort = server.post("/v1/events", json={"ereignisse": [regal]})
    assert antwort.json()["ergebnisse"][0]["ergebnis"] == "angenommen", antwort.text
    assert hole(server, "/v1/shelves", "Regale")["regale"] == [
        regal["daten"] | {"zeitpunkt": FRUEHER}]


def test_fehler_der_tabellen_ohne_werte_im_protokoll(welt, server):
    """pyspark protokolliert sonst selbst, samt Abfrage und Werten."""
    welt.sql(f"DROP TABLE {welt.tabellen.name(welt.sammlung, 'kennzahlen')}")
    try:
        vorher = len(server.protokoll.read_text())
        antwort = server.get("/v1/verkauf/kennzahlen")
        assert antwort.status_code == 503 and antwort.json()["fehler"]["code"] == "nicht_bereit"
        time.sleep(0.2)
        neu = server.protokoll.read_text()[vorher:]
        assert "Tabellen nicht lesbar" in neu
        assert welt.schema not in neu and "SELECT" not in neu and "SQLSTATE" not in neu
    finally:
        welt.lege_tabelle_an("kennzahlen")


def test_protokoll_ohne_werte(welt, server):
    assert server.get(f"/v1/captures/{daten.kennung('fehlt')}").status_code == 404
    time.sleep(0.2)
    text = server.protokoll.read_text()
    assert "GET /v1/captures/{aufnahme} 404" in text
    assert server.klartext not in text and daten.kennung("fehlt") not in text
    assert os.environ["SPARK_CONNECT_AUTHENTICATE_TOKEN"] not in text
