"""Das Startprogramm, wie der Server es aufruft, und was im Protokoll landet. Ohne Spark."""
import json
import subprocess
import sys
import threading

import kolophon_contracts as vertrag
import pytest
from kolophon_lokal import serverless

from hilfen import WURZEL, Speicher, Welt
from kolophon_pipeline import cli, einstellungen, nachgestellt

ISBN = "9783000000010"
SCHLUESSEL = "nur-ein-testwert-4711"


@pytest.fixture
def start(monkeypatch, tmp_path):
    """Ruft `lauf` mit Tabellen im Speicher auf; Katalog und Netz gibt es nicht."""
    speicher = Speicher()
    monkeypatch.setenv("SPARK_REMOTE", "sc://localhost:1")
    monkeypatch.setenv("KOLOPHON_KATALOG", "kolophon_test")
    monkeypatch.delenv("KOLOPHON_BILDER", raising=False)
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    monkeypatch.setattr(cli, "_speicher", lambda katalog: speicher)
    monkeypatch.setattr(cli, "_anschluesse", lambda konfig: (None, None))

    def aufrufen(*weitere, sammlung="probe-a", zweck="aufloesen"):
        return cli.main(["lauf", "--sammlung", sammlung, "--zweck", zweck,
                         "--wurzel", str(tmp_path), *weitere])

    aufrufen.speicher, aufrufen.wurzel = speicher, tmp_path
    return aufrufen


def test_erster_lauf_ohne_eingaben_schreibt_den_stand(start):
    assert start("--schema", "probe_a") == 0
    stand = json.loads((start.wurzel / "probe_a" / "stand.json").read_text())
    vertrag.pruefe("ablage/stand", stand)
    assert stand["stand"] is not None
    assert (stand["letzte_aenderung"], stand["letzte_rueckmeldung"]) == (0, 0)


@pytest.mark.parametrize("argumente", [
    ["lauf"],
    ["lauf", "--sammlung", "probe", "--zweck", "Geheimer Titel"],
    ["lauf", "--sammlung", "Geheimer Titel", "--zweck", "aufloesen"],
    ["lauf", "--sammlung", "probe", "--zweck", "aufloesen", "--schema", "geheimer_titel"],
])
def test_falscher_aufruf_endet_ohne_werte(start, capsys, argumente):
    try:
        code = cli.main(argumente)
    except SystemExit as ende:
        code = ende.code
    assert code == 2
    assert "eheim" not in "".join(capsys.readouterr())
    assert not start.speicher.daten


def test_ohne_umgebung_startet_nichts(monkeypatch, capsys):
    for name in ("SPARK_REMOTE", "KOLOPHON_KATALOG", "KOLOPHON_BILDER"):
        monkeypatch.delenv(name, raising=False)
    assert cli.main(["lauf", "--sammlung", "probe", "--zweck", "aufloesen"]) == 2
    assert "SPARK_REMOTE" in capsys.readouterr().err


def test_einstellungen_nehmen_regeln_und_prompts_aus_dem_repository():
    e = einstellungen.lesen({"SPARK_REMOTE": "sc://localhost:1", "KOLOPHON_KATALOG": "k",
                             "KOLOPHON_BILDER": "/nirgends"})
    assert (e.config, e.prompts) == (WURZEL / "config", WURZEL / "prompts")


def test_fehler_nennt_art_und_stelle_aber_keine_werte(
        start, monkeypatch, caplog, capsys, kleiner_kasten):
    welt = Welt(start.wurzel, kleiner_kasten, sammlung="probe-a")
    welt.lege_ab()
    monkeypatch.setenv("MISTRAL_API_KEY", SCHLUESSEL)
    monkeypatch.setattr(cli, "_anschluesse", lambda konfig: (welt.modell, welt.kataloge))
    titel = [r["titel"] for b in kleiner_kasten for r in b["ruecken"] if r["titel"]]
    echtes = start.speicher.einfuegen

    def bricht(schema, tabelle, zeilen):
        if tabelle == "katalogantworten":
            raise ValueError(f"{titel} {ISBN} {SCHLUESSEL} {zeilen}")
        echtes(schema, tabelle, zeilen)

    start.speicher.einfuegen = bricht
    assert start() == 1
    ausgabe = caplog.text + "".join(capsys.readouterr())
    assert "Lauf abgebrochen: ValueError" in ausgabe
    assert not any(wert in ausgabe for wert in [*titel, ISBN, SCHLUESSEL,
                                                nachgestellt.isbn_zu(titel[0])])


def test_zweiter_lauf_derselben_sammlung_wartet(welt):
    welt.lege_ab()
    fertig = threading.Event()

    def lauf():
        welt.lauf()
        fertig.set()

    with welt.ablage.lauf_sperre(welt.sammlung):
        faden = threading.Thread(target=lauf)
        faden.start()
        assert not fertig.wait(0.5)
        assert not welt.modell.aufrufe
    faden.join(60)
    assert fertig.is_set() and welt.zeilen("exemplare")


def test_bibliothek_hat_vorhandene_buecher(welt):
    welt.lege_ab()
    welt.lauf(zweck="bibliothek")
    assert {e["status"] for e in welt.zeilen("exemplare")} == {"vorhanden"}
    a, b = sorted(e["exemplar"] for e in welt.zeilen("exemplare"))[:2]
    welt.ereignis("status_geaendert", {"exemplar": a, "status": "abgegeben"})
    welt.ereignis("status_geaendert", {"exemplar": b, "status": "spenden"})
    welt.lauf(zweck="bibliothek")
    status = {e["exemplar"]: e["status"] for e in welt.zeilen("exemplare")}
    assert (status[a], status[b]) == ("abgegeben", "vorhanden")


def test_serverless_pruefung_findet_nichts(capsys):
    assert serverless.main([str(WURZEL / "pipeline" / "src")]) == 0, capsys.readouterr().out


# pyspark selbst, so wie es bei einem Fehler protokolliert, in einem eigenen Programm
_PYSPARK_FEHLER = '''
import sys
from types import SimpleNamespace
from pyspark.errors.exceptions.base import PySparkException

art, still = sys.argv[1], sys.argv[2] == "still"
if still:
    from kolophon_pipeline.speicher_spark import SparkSpeicher
    SparkSpeicher(None, "kolophon_test")

class Fehler(PySparkException):
    def __init__(self):
        pass
    def getQueryContext(self):
        return [SimpleNamespace(contextType=lambda: SimpleNamespace(name=art),
                                callSite=lambda: "datei:1", fragment=lambda: "Geheimer Titel")]
    def getMessage(self):
        return "Wert 'Geheimer Titel' unbrauchbar"
    def getCondition(self):
        return "CAST_INVALID_INPUT"

Fehler()._log_exception()
'''


@pytest.mark.parametrize("art", ["SQL", "DataFrame"])
def test_pyspark_protokolliert_keine_werte(art):
    def lauf(wie):
        ergebnis = subprocess.run([sys.executable, "-c", _PYSPARK_FEHLER, art, wie],
                                  capture_output=True, text=True, timeout=60, check=True)
        return ergebnis.stdout + ergebnis.stderr

    assert "Geheimer Titel" in lauf("laut"), "ohne Abschalten stünde der Wert im Protokoll"
    assert lauf("still") == ""
