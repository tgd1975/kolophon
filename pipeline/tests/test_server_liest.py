"""Der echt gestartete Server liest, was die Pipeline nach Delta schreibt, und umgekehrt.

    uv run --directory pipeline pytest -m dienste

Server und Pipeline kennen sich nur über contracts/: Der Server läuft als eigener Prozess aus
seinem Projekt, beide teilen Tabellen und Bilder.
"""
import contextlib
import json
import os
import socket
import subprocess
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta

import kolophon_contracts as vertrag
import pytest
from kolophon_core.hinweise import VON_HAND
from kolophon_lokal.pytest_fixtures import kolophon_umgebung, spark  # noqa: F401

import nachgestellt
from hilfen import WURZEL, Welt, seite, seitenbild
from kolophon_pipeline import ids
from kolophon_pipeline.speicher_spark import SparkSpeicher
from kolophon_pipeline.vorbereiten import fuer_modell

pytestmark = pytest.mark.dienste

VERSUCHE = 8  # so oft fragt ein Lesen, bis der Server die Tabellen erreicht

_DATENBANK = """
import sys, psycopg
with psycopg.connect(autocommit=True) as db:
    db.execute(sys.argv[1])
"""


def _server_python() -> str:
    env = {n: w for n, w in os.environ.items() if n != "VIRTUAL_ENV"}
    return subprocess.run(
        ["uv", "run", "--project", str(WURZEL / "server"), "--frozen", "python", "-c",
         "import sys; print(sys.executable)"],
        env=env, capture_output=True, text=True, timeout=300, check=True).stdout.strip()


def _freier_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@contextlib.contextmanager
def _server(tmp_path, welt):
    """Der Server zur Sammlung der Welt, nur über die Befehlszeile; liefert `ruf(weg, daten)`."""
    python, schema = _server_python(), welt.sammlung.replace("-", "_")
    (tmp_path / "server.toml").write_text("[pipeline]\nbefehl = []\n")
    env = os.environ | {"KOLOPHON_BILDER": str(welt.ablage.wurzel),
                        "PGOPTIONS": f"-csearch_path={schema}"}

    def rufe(*argumente):
        lauf = subprocess.run(argumente, env=env, capture_output=True, text=True, timeout=180)
        assert lauf.returncode == 0, lauf.stderr
        return lauf.stdout

    befehl = [python, "-m", "kolophon_server.cli", "--konfig", str(tmp_path / "server.toml")]
    rufe(python, "-c", _DATENBANK, f"CREATE SCHEMA {schema}")
    prozess, protokoll = None, tmp_path / "server.log"
    try:
        rufe(*befehl, "migrieren")
        rufe(*befehl, "sammlung-anlegen", welt.sammlung, "--name", "Probe", "--zweck", "aufloesen")
        schluessel = rufe(*befehl, "schluessel-erzeugen", welt.sammlung, "--name", "Testgerät")
        klartext = schluessel.strip().splitlines()[-1].split(": ", 1)[1]
        port = _freier_port()
        with open(protokoll, "wb") as ziel:
            prozess = subprocess.Popen(
                [*befehl, "start", "--anmeldung", "geraeteschluessel", "--port", str(port)],
                env=env, stdout=ziel, stderr=ziel)

        def ruf(weg: str, daten: dict | None = None, *, bild: bytes | None = None) -> dict:
            kopf = {"X-Kolophon-Geraet": klartext, "Content-Type": "application/json"}
            if bild is not None:
                kopf |= {"Content-Type": "image/jpeg", "X-Kolophon-SHA256": ids.sha256(bild)}
            anfrage = urllib.request.Request(
                f"http://127.0.0.1:{port}{weg}",
                data=bild if daten is None else json.dumps(daten).encode(),
                method="PUT" if bild is not None else None, headers=kopf)
            for versuch in range(1, VERSUCHE + 1):
                try:
                    with urllib.request.urlopen(anfrage, timeout=60) as antwort:
                        return json.loads(antwort.read())
                except urllib.error.HTTPError as fehler:
                    # „Später noch einmal“: Auf einem ausgelasteten Rechner braucht Spark länger als die
                    # Frist des Servers. Nur beim Lesen, ein Schreiben wiederholt der Test nie.
                    if fehler.code == 503 and daten is None and bild is None and versuch < VERSUCHE:
                        time.sleep(5)
                        continue
                    raise AssertionError(f"{weg}: {fehler.code} {fehler.read()!r} "
                                         f"{protokoll.read_text()}") from None

        for _ in range(600):
            assert prozess.poll() is None, protokoll.read_text()
            try:
                ruf("/v1/info")
                break
            except (urllib.error.URLError, ConnectionError):
                time.sleep(0.1)
        yield ruf
    finally:
        if prozess is not None:
            prozess.terminate()  # nur den selbst gestarteten
            prozess.wait(30)
        rufe(python, "-c", _DATENBANK, f"DROP SCHEMA {schema} CASCADE")


@pytest.fixture
def sammlung(spark, kolophon_umgebung):  # noqa: F811
    name = f"t-{uuid.uuid4().hex[:10]}"
    yield name
    schema = f"{kolophon_umgebung.katalog}.{name.replace('-', '_')}"
    for zeile in spark.sql(f"SHOW TABLES IN {schema}").collect():
        if not zeile.isTemporary:
            spark.sql(f"DROP TABLE {schema}.{zeile.tableName}").collect()
    spark.sql(f"DROP SCHEMA {schema}").collect()


def test_der_server_liest_das_ergebnis_richtig(
        tmp_path, kleiner_kasten, sammlung, spark, kolophon_umgebung):  # noqa: F811
    speicher = SparkSpeicher(spark, kolophon_umgebung.katalog)
    welt = Welt(tmp_path / "ablage", kleiner_kasten, speicher=speicher, sammlung=sammlung)
    titel = sorted({r["titel"] for b in welt.kasten for r in b["ruecken"] if r["titel"]})
    welt.lege_ab()
    welt.lauf()
    buecher = {e["gelesen_titel"]: e["exemplar"] for e in welt.zeilen("exemplare")
               if e["gelesen_titel"]}
    gesperrt, frei = buecher[titel[0]], set(buecher.values()) - {buecher[titel[0]]}
    # Steht ein Titel zweimal im Kasten, sperrt das eine Buch auch das andere. Die Kennungen sind je
    # Lauf andere, min() und max() träfen es also nur manchmal
    haeufig = Counter(e["gelesen_titel"] for e in welt.zeilen("exemplare"))
    einzeln = {n for t, n in buecher.items() if haeufig[t] == 1} & frei
    welt.ereignis("vorgemerkt", {"exemplar": gesperrt, "art_des_werts": "persoenlich",
                                 "grund": "Zettel im Buch"})
    for exemplar_titel, exemplar in sorted(buecher.items()):
        welt.ereignis("isbn_gescannt",
                      {"exemplar": exemplar, "isbn": nachgestellt.isbn_zu(exemplar_titel)})
        welt.ereignis("paket_zugeordnet", {"exemplar": exemplar, "paket": "P1"},
                      zeit="2026-11-02T10:01:00Z")
    welt.lauf()
    alle = len(welt.zeilen("exemplare"))

    with _server(tmp_path, welt) as ruf:
        def hole(weg, schema):
            antwort = ruf(weg)
            vertrag.pruefe(f"api/{schema}", antwort)
            return antwort

        def in_listen():
            listen = hole("/v1/verkauf/listen", "IsbnListen")["listen"]
            return [x for liste in listen for x in liste["eintraege"]]

        eintraege = in_listen()
        assert {x["exemplar"] for x in eintraege} == frei
        assert {x["isbn"] for x in eintraege} == {nachgestellt.isbn_zu(t) for t in titel[1:]}

        vorschlaege = {v["exemplar"]: v for v in hole(
            "/v1/verkauf/vorschlaege?limit=500", "VerkaufsVorschlaege")["eintraege"]}
        assert len(vorschlaege) == alle
        assert vorschlaege[gesperrt]["weg"] is None
        assert vorschlaege[min(frei)]["weg"] == "verkaufen"

        besonderes, = hole("/v1/verkauf/besondere", "Besondere")["buecher"]
        assert besonderes["exemplar"] == gesperrt

        kennzahlen = hole("/v1/verkauf/kennzahlen", "Kennzahlen")
        je_schritt = {z["schritt"]: z["anzahl"] for z in kennzahlen["je_schritt"]}
        assert (je_schritt["erfasst"], je_schritt["zurueckgehalten"]) == (alle, 1)
        assert kennzahlen["besondere"] == [{"art_des_werts": "persoenlich", "anzahl": 1, "offen": 1}]
        assert kennzahlen["ki_kosten_usd"] > 0 and kennzahlen["trefferquote"]

        for weg, schema in (("/v1/results?limit=500", "Rueckmeldungen"),
                            ("/v1/changes?limit=500", "Aenderungen")):
            assert hole(weg, schema)["eintraege"]

        # Eine Vormerkung über den Server: sofort aus der Liste, nach dem Lauf in der Tabelle
        ziel = min(einzeln)
        def vor(sekunden):
            return (datetime.now(UTC) - timedelta(seconds=sekunden)).strftime("%Y-%m-%dT%H:%M:%SZ")

        geraet, zeit = str(uuid.uuid4()), vor(5)
        ereignis = {
            "kennung": str(uuid.uuid4()), "geraet": geraet, "zeitpunkt": zeit,
            "sammlung": sammlung, "art": "vorgemerkt",
            "daten": {"exemplar": ziel, "art_des_werts": "geld", "grund": None}}
        ergebnis, = ruf("/v1/events", {"ereignisse": [ereignis]})["ergebnisse"]
        assert ergebnis["ergebnis"] == "angenommen", ergebnis
        assert ziel not in {x["exemplar"] for x in in_listen()}
        welt.lauf()
        assert ereignis["kennung"] in {z["ereignis"] for z in welt.zeilen("verarbeitet")}
        assert {x["exemplar"] for x in in_listen()} == frei - {ziel}
        buecher_ = hole("/v1/verkauf/besondere", "Besondere")["buecher"]
        assert {b["exemplar"] for b in buecher_} == {gesperrt, ziel}

        # Ein Nachfoto (G5): sofort aus der Liste, noch bevor die Pipeline es kennt
        nachscan = max(einzeln)
        aufnahme, nummer, bild = str(uuid.uuid4()), str(uuid.uuid4()), seitenbild("Nachfoto")
        welt.modell.seiten[ids.sha256(fuer_modell(bild, welt.konfig))] = {"unsinn": True}
        ruf("/v1/captures", {
            "aufnahme": aufnahme, "sammlung": sammlung, "geraet": geraet, "art": "buch", "exemplar": nachscan,
            "standort": {"raum": "Keller", "kasten": "K01", "boden": None}, "begonnen": vor(90)})
        ruf(f"/v1/captures/{aufnahme}/bilder/{nummer}", bild=bild)
        ruf(f"/v1/captures/{aufnahme}/abschluss", {"anzahl": 1, "abgeschlossen": vor(60), "bilder": [
            {"bild": nummer, "sha256": ids.sha256(bild), "aufgenommen": vor(70), "seite": "vorderseite"}]})

        def vorschlag():
            alle_ = hole("/v1/verkauf/vorschlaege?limit=500", "VerkaufsVorschlaege")["eintraege"]
            return next((v for v in alle_ if v["exemplar"] == nachscan), None)

        assert nachscan not in {x["exemplar"] for x in in_listen()} and vorschlag() is None

        # Endgültig gescheitert (G4): Der Server versteckt es nicht mehr, die Tabellen halten es zurück
        welt.lauf()
        assert aufnahme in {z["ereignis"] for z in welt.zeilen("verarbeitet")}
        assert nachscan not in {x["exemplar"] for x in in_listen()}
        assert (vorschlag()["weg"], vorschlag()["hinweis"]) == (None, VON_HAND)

        entscheidung = {
            "kennung": str(uuid.uuid4()), "geraet": geraet, "zeitpunkt": vor(5), "sammlung": sammlung,
            "art": "entscheidung_besonders",
            "daten": {"exemplar": nachscan, "entscheidung": "doch_verkaufen", "arten": []}}
        ergebnis, = ruf("/v1/events", {"ereignisse": [entscheidung]})["ergebnisse"]
        assert ergebnis["ergebnis"] == "angenommen", ergebnis
        welt.lauf()
        assert nachscan in {x["exemplar"] for x in in_listen()}
