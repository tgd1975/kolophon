"""Das Startprogramm, wie der Server es aufruft, und was im Protokoll landet. Ohne Spark."""
import fcntl
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import tomllib

import kolophon_contracts as vertrag
import pytest
from kolophon_lokal import serverless

import nachgestellt
from hilfen import WURZEL, Speicher, Welt
from kolophon_pipeline import cli, einstellungen, konfiguration
from kolophon_pipeline.ablage import OrdnerAblage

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


def test_genannte_eigene_listen_muessen_vorhanden_sein(start, monkeypatch, capsys, tmp_path):
    """S2: Sonst liefe die Pipeline still ohne sie und gäbe vorgemerkte Themen frei."""
    monkeypatch.setenv("KOLOPHON_BESONDERE", str(tmp_path / "geheimer-ordner" / "besondere.toml"))
    assert start() == 2
    fehler = capsys.readouterr().err
    assert "KOLOPHON_BESONDERE" in fehler and "geheimer" not in fehler
    assert not start.speicher.daten


def test_ohne_eigene_listen_warnt_der_lauf(start, monkeypatch, tmp_path, caplog):
    """Nur die Vorgabedatei fehlt: eine Warnung ohne Pfad und Werte."""
    monkeypatch.delenv("KOLOPHON_BESONDERE")
    monkeypatch.setattr(einstellungen, "_REPOSITORY", tmp_path / "geheimer-ordner")
    monkeypatch.setenv("KOLOPHON_REGELN", str(WURZEL / "config"))
    monkeypatch.setenv("KOLOPHON_PROMPTS", str(WURZEL / "prompts"))
    assert start() == 0
    warnung, = (r.getMessage() for r in caplog.records
                if r.levelname == "WARNING" and "eigenen Listen" in r.getMessage())
    assert "geheimer" not in warnung and "/" not in warnung


def test_das_protokoll_nennt_nur_die_anzahl_der_eigenen_eintraege(start, monkeypatch, tmp_path, caplog):
    datei = tmp_path / "besondere.toml"
    datei.write_text('[listen]\nthemen = ["Geheimes Thema", "Noch eines"]\norte = ["Geheimort"]\n',
                     encoding="utf-8")
    monkeypatch.setenv("KOLOPHON_BESONDERE", str(datei))
    with caplog.at_level("INFO", logger="kolophon_pipeline"):
        assert start() == 0
    assert "Eigene Listen: 3 Einträge" in caplog.text
    assert "Geheim" not in caplog.text and "eines" not in caplog.text


@pytest.mark.parametrize("inhalt, abschnitt", [
    ('themen = ["Geheimes Thema"]\n', "themen"),
    ('[orte]\nnamen = ["Geheimort"]\n', "orte"),
    ('[listen]\nverlage = "Geheimverlag"\n', "verlage"),
])
def test_unbrauchbare_eigene_listen_nennen_nur_den_abschnitt(
        start, monkeypatch, capsys, caplog, tmp_path, inhalt, abschnitt):
    """G2"""
    datei = tmp_path / "besondere.toml"
    datei.write_text(inhalt, encoding="utf-8")
    monkeypatch.setenv("KOLOPHON_BESONDERE", str(datei))
    assert start() == 2
    meldung = capsys.readouterr().err + caplog.text
    assert abschnitt in meldung and "Geheim" not in meldung
    assert not start.speicher.daten


@pytest.mark.parametrize("inhalt", ["", "[listen]\nthemen = []\n"])
def test_eigene_listen_ohne_eintraege_warnen(start, monkeypatch, caplog, tmp_path, inhalt):
    """G2: Die Datei ist da, wirkt aber nicht."""
    datei = tmp_path / "besondere.toml"
    datei.write_text(inhalt, encoding="utf-8")
    monkeypatch.setenv("KOLOPHON_BESONDERE", str(datei))
    assert start() == 0
    warnung, = (r.getMessage() for r in caplog.records
                if r.levelname == "WARNING" and "Eigene Listen" in r.getMessage())
    assert "0 Einträge" in warnung


class _Anpassbar:
    """Merkt sich den Aufruf und ob dabei die Laufsperre gehalten wurde."""

    def __init__(self, wurzel):
        self.wurzel, self.aufrufe = wurzel, []

    def anpassen(self, schema, ausfuehren=False):
        with (self.wurzel / schema / ".lauf.lock").open("a") as datei:
            try:
                fcntl.flock(datei, fcntl.LOCK_EX | fcntl.LOCK_NB)
                gesperrt = False
            except BlockingIOError:
                gesperrt = True
        self.aufrufe.append((schema, ausfuehren, gesperrt))
        return {"verkauf": ["gruppe"]}


@pytest.mark.parametrize("schalter", [[], ["--ausfuehren"]])
def test_anpassen_aendert_nur_mit_ausfuehren_und_unter_der_laufsperre(
        start, monkeypatch, caplog, schalter):
    speicher = _Anpassbar(start.wurzel)
    monkeypatch.setattr(cli, "_speicher", lambda katalog: speicher)
    with caplog.at_level("INFO", logger="kolophon_pipeline"):
        assert cli.main(["anpassen", "--sammlung", "probe-a", "--wurzel", str(start.wurzel),
                         *schalter]) == 0
    assert speicher.aufrufe == [("probe_a", bool(schalter), True)]
    assert all(wort in caplog.text for wort in ("kolophon_test", "verkauf", "gruppe"))
    assert ("--ausfuehren" in caplog.text) is not bool(schalter)


def test_eigene_listen_ergeben_gruende(start, monkeypatch, tmp_path, kleiner_kasten):
    """T2: von der Datei bis zur Zeile in `besondere`."""
    welt = Welt(start.wurzel, kleiner_kasten, sammlung="probe-a")
    welt.lege_ab()
    titel = sorted({r["titel"] for b in kleiner_kasten for r in b["ruecken"] if r["titel"]})[0]
    datei = tmp_path / "besondere.toml"
    datei.write_text(f"[listen]\nthemen = [{json.dumps(titel)}]\n", encoding="utf-8")
    monkeypatch.setenv("KOLOPHON_BESONDERE", str(datei))
    monkeypatch.setattr(cli, "_anschluesse", lambda konfig: (welt.modell, welt.kataloge))
    assert start() == 0
    gruende = [z for z in start.speicher.lesen("probe_a", "besondere")
               if z["art_des_werts"] == "regional_thematisch"]
    assert gruende and {(z["quelle"], z["titel"]) for z in gruende} == {("regel", titel)}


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


def _befehl_des_servers(**werte) -> list[str]:
    """Wie `server` ihn aus config/server.toml bildet."""
    befehl = tomllib.loads((WURZEL / "config" / "server.toml").read_text())["pipeline"]["befehl"]
    for platz, wert in werte.items():
        befehl = [teil.replace("{" + platz + "}", wert) for teil in befehl]
    return befehl


def test_der_befehl_des_servers_startet_die_pipeline(tmp_path):
    """Ohne Handgriff, im Ordner des Repositories. Ohne Spark bleibt es beim Hinweis."""
    befehl = _befehl_des_servers(
        sammlung="probe-a", schema="probe_a", zweck="aufloesen", wurzel=str(tmp_path))
    umgebung = {n: w for n, w in os.environ.items() if n != "SPARK_REMOTE"}
    lauf = subprocess.run(befehl, cwd=WURZEL, env=umgebung, capture_output=True, text=True,
                          timeout=600)
    assert lauf.returncode == 2, lauf.stderr
    assert "SPARK_REMOTE" in lauf.stderr


_HAELT_DIE_SPERRE = """
import os, pathlib, sys, time
from kolophon_pipeline.ablage import OrdnerAblage
wurzel = pathlib.Path(sys.argv[1])
with OrdnerAblage(wurzel).lauf_sperre("probe"):
    (wurzel / "halb").write_text(str(os.getpid()))
    (wurzel / "halb").rename(wurzel / "pid")
    for _ in range(1200):
        if (wurzel / "frei").exists():
            break
        time.sleep(0.05)
"""


def _lebt(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_abgebrochener_start_laesst_keinen_zweiten_lauf_daneben(tmp_path):
    """Der Server beendet nach der Zeitgrenze nur `uv`. Läuft Python weiter, hält es die Sperre."""
    befehl = _befehl_des_servers()
    vorne = befehl[:befehl.index("kolophon-pipeline")]
    uv = subprocess.Popen(
        [*vorne, "python", "-c", _HAELT_DIE_SPERRE, str(tmp_path)], cwd=WURZEL)
    pid_datei, bekommen = tmp_path / "pid", threading.Event()
    try:
        for _ in range(2400):
            if pid_datei.exists():
                break
            time.sleep(0.05)
        pid = int(pid_datei.read_text())
        uv.kill()  # so bricht `subprocess.run` nach der Zeitgrenze ab
        uv.wait(10)

        def zweiter_lauf():
            with OrdnerAblage(tmp_path).lauf_sperre("probe"):
                bekommen.set()

        zweiter = threading.Thread(target=zweiter_lauf, daemon=True)
        zweiter.start()
        if _lebt(pid):
            assert not bekommen.wait(0.5), "zweiter Lauf neben dem übrig gebliebenen"
        (tmp_path / "frei").touch()
        assert bekommen.wait(30), "nach dem Ende ist die Sperre frei"
    finally:
        (tmp_path / "frei").touch()
        uv.kill()


def test_sperre_liegt_im_ordner_der_sammlung(tmp_path, monkeypatch):
    """Nicht unter einem erratbaren Namen in /tmp, wo ein anderer sie vorab anlegen kann."""
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path / "gibt-es-nicht"))
    with OrdnerAblage(tmp_path).lauf_sperre("probe-a"):
        assert (tmp_path / "probe_a" / ".lauf.lock").is_file()


@pytest.mark.parametrize("weitere, neu", [([], False), (["--neu-lesen"], True)])
def test_aufruf_reicht_zweck_und_neu_lesen_weiter(start, monkeypatch, weitere, neu):
    laeufe = []
    monkeypatch.setattr(cli, "lauf", laeufe.append)
    assert start(*weitere, zweck="bibliothek") == 0
    (k,) = laeufe
    assert (k.zweck, k.ki.neu, k.sammlung) == ("bibliothek", neu, "probe-a")


def test_modell_gibt_es_nur_mit_schluessel(monkeypatch, caplog):
    konfig = konfiguration.laden(WURZEL / "config", WURZEL / "prompts")
    monkeypatch.delenv("MISTRAL_API_KEY", raising=False)
    assert cli._anschluesse(konfig)[0] is None
    monkeypatch.setenv("MISTRAL_API_KEY", SCHLUESSEL)
    modell, abruf = cli._anschluesse(konfig)
    assert modell.adresse == konfig.ki["adresse"] and abruf
    assert SCHLUESSEL not in caplog.text


def test_andere_sammlungen_warten_nicht(tmp_path):
    ablage = OrdnerAblage(tmp_path)
    durch = threading.Event()

    def andere():
        with ablage.lauf_sperre("probe-b"):
            durch.set()

    with ablage.lauf_sperre("probe-a"):
        faden = threading.Thread(target=andere)
        faden.start()
        assert durch.wait(5)
    faden.join(5)
