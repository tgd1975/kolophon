"""Der ganze Weg gegen Spark, Delta, Unity Catalog und PostgreSQL der lokalen Umgebung.

    uv run --directory sicherung pytest -m dienste

Zwei eigene Umgebungen unter ~/.cache/kolophon/sicherung-tests/: In A entsteht über Server und
Pipeline ein erfundener Bestand und wird gesichert, in die leere B wird er wiederhergestellt.
Nur Modell und Kataloge sind nachgestellt. Die Testumgebung muss gestoppt sein.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

import kolophon_contracts as vertrag
import pytest
from kolophon_lokal import einstellungen as lokal
from kolophon_lokal.pytest_fixtures import umgebung_fuer_tests

import erfunden
import nachgestellt
from conftest import PASSWORT, keine_eigenen_listen  # noqa: F401
from hilfen import Welt, baue_kasten

pytestmark = pytest.mark.dienste

WURZEL = Path(__file__).resolve().parents[2]
ZEIT = "2026-11-01T10:00:00Z"
GERAET = "00000000-0000-4000-8000-0000000000d1"
EIGENE = "# erfundene eigene Liste\n"
# Von Hand aufgezählt und an jedem Teil des Werkzeugs vorbei gelesen: Tabelle -> Spalte der Sammlung
SERVER_TABELLEN = {"sammlungen": "kennung", "aufnahmen": "sammlung", "bilder": "sammlung",
                   "ereignisse": "sammlung"}


def neue_kennung() -> str:
    return str(uuid.uuid4())


def datenbank_direkt() -> dict[str, list[dict]]:
    """Jede Zeile jeder Datentabelle des Servers, direkt mit SELECT *."""
    import psycopg
    from psycopg.rows import dict_row

    with psycopg.connect(row_factory=dict_row) as db:
        da = {z["table_name"] for z in db.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = current_schema()").fetchall()}
        if not da:
            return {t: [] for t in SERVER_TABELLEN}
        # Eine neue Tabelle des Servers soll hier auffallen
        assert da == {*SERVER_TABELLEN, "schluessel", "migrationen"}
        return {t: sorted(db.execute(f"SELECT * FROM {t}").fetchall(), key=repr)
                for t in SERVER_TABELLEN}


def ohne_sammlung(zeilen: dict[str, list[dict]], sammlung: str) -> dict[str, list[dict]]:
    return {t: [z for z in zeilen[t] if z[spalte] != sammlung]
            for t, spalte in SERVER_TABELLEN.items()}


@pytest.fixture(scope="module")
def basis():
    ordner = lokal.lade("test").cache / "sicherung-tests" / uuid.uuid4().hex[:10]
    ordner.mkdir(parents=True)
    yield ordner
    shutil.rmtree(ordner, ignore_errors=True)


def _vergleichbar(zeilen: list[dict]) -> list[str]:
    """Unabhängig von der Reihenfolge der Zeilen und Spalten."""
    return sorted(repr(dict(sorted(z.items()))) for z in zeilen)


class Umgebung:
    """Eine laufende Umgebung mit eigenem Datenordner und den Anschlüssen des Werkzeugs."""

    def __init__(self, e):
        from pyspark.sql import SparkSession

        from kolophon_sicherung import orte
        from kolophon_sicherung.datenbank import Datenbank
        from kolophon_sicherung.tabellen import SparkTabellen

        self.e = e
        self.spark = SparkSession.builder.getOrCreate()
        self.orte = orte.Orte(e.bilder, orte.besondere_datei(e.bilder))
        self.tabellen = SparkTabellen(self.spark, e.katalog)
        self.datenbank = Datenbank()

    def werkzeug(self, *argumente, passwort=PASSWORT) -> subprocess.CompletedProcess:
        """Wie der Besitzer: die Befehlszeile in einem eigenen Prozess."""
        lauf = subprocess.run([sys.executable, "-m", "kolophon_sicherung.cli", *map(str, argumente)],
                              input=passwort + "\n", capture_output=True, text=True, timeout=600)
        assert passwort not in lauf.stdout + lauf.stderr
        return lauf

    def inhalt_tabellen(self, sammlung) -> dict:
        schema = sammlung.replace("-", "_")
        return {name: _vergleichbar(self.tabellen.lesen(schema, name).to_pylist())
                for name in self.tabellen.vorhandene(schema)}

    def dateien(self) -> dict:
        ergebnis = {}
        for wurzel in (self.orte.bilder, self.orte.pilot_wurzel):
            ergebnis |= {p.relative_to(self.e.datenordner).as_posix(): p.read_bytes()
                         for p in wurzel.rglob("*") if p.is_file() and not p.name.startswith(".")}
        return ergebnis

    def server(self, schluessel):
        from fastapi.testclient import TestClient

        from kolophon_server import grenzen
        from kolophon_server.ablage import Ablage
        from kolophon_server.app import create_app
        from kolophon_server.dienste import Dienste
        from kolophon_server.einstellungen import Einstellungen
        from kolophon_server.speicher.postgres import SpeicherInPostgres
        from kolophon_server.tabellen.spark import TabellenInSpark

        class OhnePipeline:  # Läufe startet der Test selbst
            def anstossen(self, sammlung): pass

        app = create_app(Dienste(
            speicher=SpeicherInPostgres(), ablage=Ablage(self.e.bilder), pipeline=OhnePipeline(),
            tabellen=TabellenInSpark(self.e.katalog), einstellungen=Einstellungen(),
            grenzen=grenzen.lade(WURZEL / "config" / "grenzen.toml")), anmeldung="geraeteschluessel")
        return TestClient(app, headers={"X-Kolophon-Geraet": schluessel})

    def welt(self, sammlung, kasten) -> Welt:
        from kolophon_pipeline.speicher_spark import SparkSpeicher

        return Welt(self.e.bilder, kasten, speicher=SparkSpeicher(self.spark, self.e.katalog),
                    sammlung=sammlung)


def umgebung(basis: Path, name: str):
    """Als Kontext: startet die Umgebung mit eigenem Datenordner und stoppt sie wieder."""
    import contextlib

    @contextlib.contextmanager
    def laeuft():
        with pytest.MonkeyPatch.context() as mp:
            mp.setenv("KOLOPHON_CONFIG", str(basis / "konfig"))
            mp.delenv("KOLOPHON_BESONDERE", raising=False)
            with umgebung_fuer_tests(lokal.lade("test", wurzel=basis / name)) as e:
                u = Umgebung(e)
                try:
                    yield u
                finally:
                    u.spark.stop()

    return laeuft()


def neuer_schluessel(sammlung: str) -> str:
    from kolophon_server import verwaltung
    from kolophon_server.speicher.postgres import SpeicherInPostgres

    return verwaltung.erzeuge_schluessel(SpeicherInPostgres(), sammlung, "Testgerät",
                                         datetime.now(UTC)).klartext


def antworten(server) -> dict:
    """Was die App sieht."""
    aus = {}
    verkauf = [f"/v1/verkauf/{name}" for name in ("vorschlaege", "listen", "besondere", "kennzahlen")]
    for pfad in ("/v1/info", "/v1/changes?since=0", "/v1/results?since=0", *verkauf):
        antwort = server.get(pfad)
        assert antwort.status_code == 200, (pfad, antwort.text)
        aus[pfad] = antwort.json()
    for name in ("changes", "results"):
        letzte = aus[f"/v1/{name}?since=0"]["naechste"]
        aus[f"{name}-nichts-neues"] = server.get(f"/v1/{name}?since={letzte}").json()
    return aus


def erfasse(server, sammlung: str, kasten: list[dict]) -> list[str]:
    """Eine Aufnahme und ein Ereignis über die API. Liefert ihre Kennungen."""
    import hashlib

    aufnahme = neue_kennung()
    standort = {"raum": "Testraum", "kasten": "K01", "boden": None}
    koerper = {"aufnahme": aufnahme, "sammlung": sammlung, "geraet": GERAET, "art": "kasten",
               "standort": standort, "begonnen": ZEIT}
    assert server.post("/v1/captures", json=koerper).status_code == 201
    angaben = []
    for bild in kasten:
        kennung, summe = neue_kennung(), hashlib.sha256(bild["inhalt"]).hexdigest()
        antwort = server.put(f"/v1/captures/{aufnahme}/bilder/{kennung}", content=bild["inhalt"],
                             headers={"X-Kolophon-SHA256": summe, "Content-Type": "image/jpeg"})
        assert antwort.status_code == 201, antwort.text
        angaben.append({"bild": kennung, "sha256": summe, "aufgenommen": ZEIT})
    antwort = server.post(f"/v1/captures/{aufnahme}/abschluss",
                          json={"anzahl": len(angaben), "abgeschlossen": ZEIT, "bilder": angaben})
    assert antwort.status_code == 200, antwort.text
    ereignis = sende(server, sammlung, "isbn_gescannt",
                     {"isbn": "9783000000010", "standort": standort})
    return [aufnahme, *(a["bild"] for a in angaben), ereignis]


def sende(server, sammlung: str, art: str, daten: dict, zeitpunkt=ZEIT) -> str:
    ereignis = {"kennung": neue_kennung(), "geraet": GERAET, "zeitpunkt": zeitpunkt,
                "sammlung": sammlung, "art": art, "daten": daten}
    antwort = server.post("/v1/events", json={"ereignisse": [ereignis]})
    assert antwort.json()["ergebnisse"][0]["ergebnis"] == "angenommen", antwort.text
    return ereignis["kennung"]


def test_sichern_und_in_eine_leere_umgebung_wiederherstellen(basis, tmp_path, monkeypatch):
    kasten = baue_kasten(tmp_path / "kasten", 3, boeden=1, bilder_je_boden=2)
    probe, voll = f"t-{uuid.uuid4().hex[:8]}", f"q-{uuid.uuid4().hex[:8]}"
    ziel = tmp_path / "datentraeger"
    ziel.mkdir()

    with umgebung(basis, "a") as a:
        vorher = _baue_bestand(a, probe, voll, kasten)
        _server_schreibt_waehrend_der_sicherung_nicht(a, probe)

        for sammlung in (probe, voll):
            lauf = a.werkzeug("sichern", sammlung, "--ziel", ziel)
            assert lauf.returncode == 0, lauf.stdout + lauf.stderr
        dateien = sorted(ziel.iterdir(), key=lambda p: p.name.startswith("q-"), reverse=True)
        assert len(dateien) == 2 and all(p.name.endswith(".sicherung.gpg") for p in dateien)
        _ohne_geraeteschluessel(dateien, vorher["schluessel"])
        _nichts_von_der_anderen_sammlung(dateien, vorher["fremd"], vorher["eigene_kennungen"])

        # In die volle Umgebung geht nichts, und es ändert sich nichts
        lauf = a.werkzeug("wiederherstellen", *dateien)
        assert lauf.returncode == 1 and "leere Umgebung" in lauf.stderr
        assert a.dateien() == vorher["alle_dateien"] and datenbank_direkt() == vorher["alle_zeilen"]

    with umgebung(basis, "b") as b:
        lauf = b.werkzeug("wiederherstellen", *dateien, passwort="nur für den Test: verkehrt 8")
        assert lauf.returncode == 1 and "falsches Passwort" in lauf.stderr
        assert not b.dateien() and not b.tabellen.belegt() and not b.datenbank.belegt()
        _abbruch_vor_dem_abschluss_nimmt_alles_zurueck(b, vorher["datenbank"])

        lauf = b.werkzeug("wiederherstellen", *dateien)
        assert lauf.returncode == 0, lauf.stdout + lauf.stderr
        assert "fotos: In der Sicherung fehlen boden" in lauf.stdout

        # Anzahl und Inhalt jeder Tabelle, die Datenbank und jede Datei
        for sammlung in (probe, voll):
            jetzt = b.inhalt_tabellen(sammlung)
            for name, zeilen in vorher["tabellen"][sammlung].items():
                assert jetzt[name] == zeilen, (sammlung, name)
            assert not any(jetzt[n] for n in set(jetzt) - set(vorher["tabellen"][sammlung]))
        assert _fehlende_spalten(b, voll.replace("-", "_")) == {}  # nichts mehr anzupassen
        assert datenbank_direkt() == vorher["datenbank"]
        assert b.dateien() == vorher["dateien"]
        assert b.orte.besondere.read_text() == EIGENE
        assert b.datenbank.belegt() and "schluessel" not in b.datenbank.belegt()

        lauf = b.werkzeug("wiederherstellen", *dateien)
        assert lauf.returncode == 1 and "leere Umgebung" in lauf.stderr

        _app_merkt_nichts_und_die_pipeline_laeuft_weiter(b, probe, kasten, vorher)
        assert "schluessel" in b.datenbank.belegt()  # ein neuer Schlüssel zählt als belegt
        _migration_sichert_vorher(b, tmp_path, monkeypatch)


def _baue_bestand(a: Umgebung, probe: str, voll: str, kasten) -> dict:
    from kolophon_server import verwaltung
    from kolophon_server.ablage import Ablage
    from kolophon_server.speicher.postgres import SpeicherInPostgres

    speicher = SpeicherInPostgres()
    speicher.migriere()
    verwaltung.lege_sammlung_an(speicher, Ablage(a.e.bilder), probe, "Probe", "aufloesen")
    schluessel = neuer_schluessel(probe)
    a.orte.besondere.write_text(EIGENE, encoding="utf-8")

    welt = a.welt(probe, kasten)
    welt.lauf()  # legt Tabellen und stand.json an
    with a.server(schluessel) as server:
        eigene_kennungen = erfasse(server, probe, kasten)
        welt.lauf()
        gesehen = antworten(server)
    assert gesehen["/v1/changes?since=0"]["eintraege"] and gesehen["/v1/info"]["datenbestand"]

    # Eine zweite Sammlung im Server, mit eigener Aufnahme: Sie wird nicht gesichert
    fremd = f"f-{uuid.uuid4().hex[:8]}"
    verwaltung.lege_sammlung_an(speicher, Ablage(a.e.bilder), fremd, "Andere", "aufloesen")
    fremder_schluessel = neuer_schluessel(fremd)
    with a.server(fremder_schluessel) as server:
        fremde_kennungen = [fremd, fremd.replace("-", "_"), *erfasse(server, fremd, kasten)]

    # Eine Sammlung wie beim Pilot: nicht im Server, dafür jede Tabelle mit jedem Spaltentyp
    schema = voll.replace("-", "_")
    a.tabellen.anlegen(schema)
    weg = "pakete"  # eine fehlt
    a.spark.sql(f"DROP TABLE {a.e.katalog}.{schema}.{weg}").collect()
    for name in vertrag.tabellen():
        if name != weg:
            a.tabellen.einfuegen(schema, name, erfunden.zeilen(name))
    ordner = a.orte.sammlung(voll)
    (ordner / "bilder").mkdir(parents=True)
    (ordner / "bilder" / "erfunden.bin").write_bytes(os.urandom(3_000_000))
    (a.orte.pilot(voll) / "vorlage").mkdir(parents=True)
    (a.orte.pilot(voll) / "vorlage" / "K01.B1.csv").write_text("richtig\n")

    ohne_boden = _altstand_wie_vor_anpassen(a, schema)

    tabellen = {s: a.inhalt_tabellen(s) for s in (probe, voll)}
    tabellen[voll]["fotos"] = _vergleichbar([z | {"boden": None} for z in ohne_boden])
    assert set(tabellen[probe]) == set(vertrag.tabellen())
    # Gefüllt von der Pipeline selbst, nicht nur von Hand
    assert all(tabellen[probe][name] for name in ("verkauf", "kennzahlen", "exemplare"))
    assert all(len(z) == 3 for z in tabellen[voll].values()) and weg not in tabellen[voll]
    assert _fehlende_spalten(a, schema) == {"fotos": ["boden"]}
    alle_zeilen, alle_dateien = datenbank_direkt(), a.dateien()
    erwartet = ohne_sammlung(alle_zeilen, fremd)
    assert all(erwartet.values()) and all(
        len(alle_zeilen[t]) > len(erwartet[t]) for t in SERVER_TABELLEN)
    ordner_fremd = f"bilder/{fremd.replace('-', '_')}/"
    dateien = {name: inhalt for name, inhalt in alle_dateien.items() if not name.startswith(ordner_fremd)}
    assert len(dateien) < len(alle_dateien)
    return {"tabellen": tabellen, "datenbank": erwartet, "alle_zeilen": alle_zeilen,
            "dateien": dateien, "alle_dateien": alle_dateien, "antworten": gesehen,
            "stand": welt.stand(), "schluessel": [schluessel, fremder_schluessel],
            "fremd": fremde_kennungen, "eigene_kennungen": eigene_kennungen}


def _fehlende_spalten(u: Umgebung, schema: str) -> dict:
    """Was `kolophon-pipeline anpassen` nennt."""
    from kolophon_pipeline.speicher_spark import SparkSpeicher

    return SparkSpeicher(u.spark, u.e.katalog).anpassen(schema)


def _altstand_wie_vor_anpassen(a: Umgebung, schema: str) -> list[dict]:
    """Die Tabelle fotos ohne die freiwillige Spalte boden. Liefert ihre Zeilen."""
    voll = f"{a.e.katalog}.{schema}.fotos"
    spalten = [s for s in vertrag.tabelle("fotos")["spalten"] if s["name"] != "boden"]
    alt = a.spark.table(voll).select(*[s["name"] for s in spalten]).toArrow()
    a.spark.sql(f"DROP TABLE {voll}").collect()
    felder = ", ".join(f"{s['name']} {s['typ']}{' NOT NULL' if s['pflicht'] else ''}" for s in spalten)
    a.spark.sql(f"CREATE TABLE {voll} ({felder}) USING DELTA").collect()
    a.spark.createDataFrame(alt).writeTo(voll).append()
    return alt.to_pylist()


def _server_schreibt_waehrend_der_sicherung_nicht(a: Umgebung, sammlung: str) -> None:
    import psycopg

    einfuegen = ("INSERT INTO ereignisse (sammlung, kennung, art, inhalt, empfangen) "
                 "VALUES (%s, %s, 'x', '{}', 'x')")
    with a.datenbank.gesperrt() as stand:
        with psycopg.connect(autocommit=True) as server:
            server.execute("SET lock_timeout = '1s'")
            with pytest.raises(psycopg.errors.LockNotAvailable):
                server.execute(einfuegen, (sammlung, neue_kennung()))
            assert server.execute("SELECT count(*) FROM ereignisse").fetchone()[0]  # lesen geht
        assert stand.zeilen(sammlung)["ereignisse"]


def _eintraege(datei: Path) -> dict[str, bytes]:
    from kolophon_sicherung import archiv

    eintraege = {}
    archiv.lies(datei, PASSWORT, eintraege.__setitem__)
    return eintraege


def _ohne_geraeteschluessel(dateien: list[Path], klartexte: list[str]) -> None:
    import psycopg

    with psycopg.connect() as db:
        hashwerte = [h for h, in db.execute("SELECT hash FROM schluessel").fetchall()]
    assert len(hashwerte) == len(klartexte) == 2
    for datei in dateien:
        eintraege = _eintraege(datei)
        assert not [n for n in eintraege if "schluessel" in n]
        alles = b"".join(eintraege.values())
        for geheim in (*klartexte, *hashwerte):
            assert geheim.encode() not in alles


def _nichts_von_der_anderen_sammlung(dateien: list[Path], fremde: list[str],
                                     eigene: list[str]) -> None:
    """In keinem Eintrag steht eine Kennung der nicht gesicherten Sammlung, auch nicht in Parquet."""
    import pyarrow.parquet

    texte = []
    for datei in dateien:
        for name, inhalt in _eintraege(datei).items():
            if name.endswith(".parquet"):
                inhalt = repr(pyarrow.parquet.read_table(io.BytesIO(inhalt)).to_pylist()).encode()
            texte += [name.encode(), inhalt]
    alles = b"\n".join(texte)
    assert all(k.encode() in alles for k in eigene)  # die Suche findet, was da ist
    assert not [k for k in fremde if k.encode() in alles]


def _abbruch_vor_dem_abschluss_nimmt_alles_zurueck(b: Umgebung, zeilen: dict) -> None:
    """Eine echte Transaktion: Schema und Zeilen sind weg, wenn `vor_abschluss` scheitert."""
    class Abbruch(Exception):
        pass

    def bricht_ab():
        raise Abbruch

    with pytest.raises(Abbruch):
        b.datenbank.einspielen(zeilen, ["0001_anfang.sql"], bricht_ab)
    assert not b.datenbank.belegt() and not b.datenbank.migrationen()


def _app_merkt_nichts_und_die_pipeline_laeuft_weiter(b: Umgebung, probe: str, kasten, vorher) -> None:
    welt = b.welt(probe, kasten)
    schluessel = neuer_schluessel(probe)
    with b.server(schluessel) as server:
        assert antworten(server) == vorher["antworten"]

        welt.lauf()
        assert b.inhalt_tabellen(probe) == vorher["tabellen"][probe]
        assert welt.stand() == vorher["stand"]
        assert welt.modell.aufrufe == [] and welt.kataloge.abrufe == []

        # Neues zählt weiter: alte Nummern bleiben, neue schließen an
        alt = vorher["stand"]["letzte_aenderung"]
        exemplar = next(e for e in vorher["antworten"]["/v1/changes?since=0"]["eintraege"]
                        if e["art"] == "exemplar")["kennung"]
        sende(server, probe, "angabe_korrigiert",
              {"exemplar": exemplar, "feld": "titel", "wert": "Erfundener neuer Titel"},
              "2026-11-02T10:00:00Z")
        welt.uhr.weiter(days=1)
        welt.lauf()
        nachher = server.get(f"/v1/changes?since={alt}").json()["eintraege"]
        assert nachher and min(e["nummer"] for e in nachher) == alt + 1
        assert welt.stand()["datenbestand"] == vorher["stand"]["datenbestand"]
        assert set(vorher["tabellen"][probe]["aenderungen"]) <= set(
            b.inhalt_tabellen(probe)["aenderungen"])


def _migration_sichert_vorher(b: Umgebung, tmp_path: Path, monkeypatch) -> None:
    """Zuletzt: Danach hat die Datenbank dieser Wegwerf-Umgebung eine Spalte mehr."""
    import psycopg
    from kolophon_server import cli as server_cli
    from kolophon_server.speicher import postgres

    from kolophon_sicherung import cli, datenbank
    from kolophon_sicherung.sicherung import pruefe

    migrationen = tmp_path / "migrationen"
    shutil.copytree(postgres.MIGRATIONEN, migrationen)
    (migrationen / "0002_test.sql").write_text("ALTER TABLE sammlungen ADD COLUMN notiz text;")
    monkeypatch.setattr(postgres, "MIGRATIONEN", migrationen)
    monkeypatch.setattr(datenbank, "MIGRATIONEN", migrationen)

    def spalten():
        with psycopg.connect() as db:
            return {z[0] for z in db.execute("SELECT column_name FROM information_schema.columns "
                                             "WHERE table_name = 'sammlungen'").fetchall()}

    assert server_cli.main(["migrieren"]) == 1 and "notiz" not in spalten()
    ziel = tmp_path / "vor-der-migration"
    ziel.mkdir()
    monkeypatch.setattr("sys.stdin", io.StringIO(PASSWORT + "\n"))
    assert cli.main(["migrieren", "--ziel", str(ziel)]) == 0
    assert "notiz" in spalten()
    datei, = ziel.iterdir()
    assert pruefe(datei, PASSWORT).verzeichnis["datenbank"]["migrationen"] == ["0001_anfang.sql"]
