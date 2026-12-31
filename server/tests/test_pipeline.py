"""Pipeline-Start: nie zwei Läufe zugleich, und nach einem laufenden folgt genau ein weiterer."""
import logging
import os
import sys
import threading
import time

import pytest

from kolophon_server.pipeline import Pipelinestart
from kolophon_server.speicher import Sammlung

A = Sammlung("probe-a", "A", "aufloesen")
B = Sammlung("regal", "B", "bibliothek")

# Schreibt, womit er gestartet wurde, und wartet dann auf die Datei "frei"
SKRIPT = """
import os, sys, time, pathlib
wurzel = pathlib.Path(sys.argv[4])
def notiere(text):
    with open(wurzel / "laeufe", "a") as datei:
        datei.write(text + "\\n")
notiere(" ".join(["an", *sys.argv[1:4], os.environ["KOLOPHON_KATALOG"],
                  str("KOLOPHON_SAMMLUNG" in os.environ or "KOLOPHON_ZWECK" in os.environ)]))
for _ in range(2000):
    if (wurzel / "frei").exists():
        break
    time.sleep(0.005)
print("Ausgabe des Laufs")
notiere("aus " + sys.argv[1])
"""
BEFEHL = [sys.executable, "-c", SKRIPT, "{sammlung}", "{schema}", "{zweck}", "{wurzel}"]


def zeilen(wurzel):
    datei = wurzel / "laeufe"
    return datei.read_text().splitlines() if datei.exists() else []


def bis(bedingung):
    for _ in range(2000):
        if bedingung():
            return
        time.sleep(0.005)
    pytest.fail("Lauf kam nicht")


UMGEBUNG = {"KOLOPHON_KATALOG": "katalog_x"}


def test_waehrend_eines_laufs_folgt_genau_ein_weiterer(tmp_path, monkeypatch):
    monkeypatch.delenv("KOLOPHON_SAMMLUNG", raising=False)
    monkeypatch.delenv("KOLOPHON_ZWECK", raising=False)
    pipeline = Pipelinestart(BEFEHL, tmp_path, protokoll=str(tmp_path / "pipeline.log"),
                             umgebung=UMGEBUNG)
    pipeline.anstossen(A)
    bis(lambda: zeilen(tmp_path))
    beginn = time.monotonic()
    for _ in range(5):
        pipeline.anstossen(A)
    assert time.monotonic() - beginn < 1, "anstossen wartet nicht auf den Lauf"
    (tmp_path / "frei").touch()
    assert pipeline.warte(10)
    an = "an probe-a probe_a aufloesen katalog_x False"
    assert zeilen(tmp_path) == [an, "aus probe-a", an, "aus probe-a"]
    assert (tmp_path / "pipeline.log").read_text().count("Ausgabe des Laufs") == 2


def test_sammlungen_laufen_nacheinander(tmp_path):
    pipeline = Pipelinestart(BEFEHL, tmp_path, umgebung=UMGEBUNG)
    pipeline.anstossen(A)
    pipeline.anstossen(B)
    (tmp_path / "frei").touch()
    assert pipeline.warte(10)
    assert [z.split()[:2] for z in zeilen(tmp_path)] == [
        ["an", "probe-a"], ["aus", "probe-a"], ["an", "regal"], ["aus", "regal"]]


def test_nach_dem_ende_geht_es_wieder(tmp_path):
    (tmp_path / "frei").touch()
    pipeline = Pipelinestart(BEFEHL, tmp_path, umgebung=UMGEBUNG)
    for erwartet in (2, 4):
        pipeline.anstossen(A)
        assert pipeline.warte(10)
        assert len(zeilen(tmp_path)) == erwartet


def test_ohne_befehl_passiert_nichts(tmp_path):
    pipeline = Pipelinestart([], tmp_path)
    pipeline.anstossen(A)
    assert pipeline.warte(0) and pipeline.fuehre_aus(A)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("befehl", [
    ["/gibt/es/nicht"], [sys.executable, "-c", "raise SystemExit(3)"],
], ids=["fehlt", "scheitert"])
def test_ein_gescheiterter_lauf_wirft_nicht(tmp_path, caplog, befehl):
    pipeline = Pipelinestart(befehl, tmp_path)
    with caplog.at_level(logging.ERROR, logger="kolophon_server"):
        pipeline.anstossen(A)
        assert pipeline.warte(10)
        assert not pipeline.fuehre_aus(A)
    assert "Pipeline" in caplog.text


def test_platzhalter_nur_die_bekannten(tmp_path):
    """Werte kommen als einzelne Argumente an, ohne Shell und ohne weiteres Formatieren."""
    skript = "import sys, pathlib; pathlib.Path(sys.argv[1], 'x').write_text(sys.argv[2])"
    pipeline = Pipelinestart(
        [sys.executable, "-c", skript, "{wurzel}", "{anderes} $(id) {sammlung}"], tmp_path)
    assert pipeline.fuehre_aus(A)
    assert (tmp_path / "x").read_text() == "{anderes} $(id) probe-a"


def test_zu_langer_lauf_wird_abgebrochen(tmp_path, caplog):
    skript = "import sys, time, pathlib; time.sleep(30); pathlib.Path(sys.argv[1], 'x').touch()"
    pipeline = Pipelinestart([sys.executable, "-c", skript, "{wurzel}"], tmp_path, zeitgrenze=0.5)
    beginn = time.monotonic()
    with caplog.at_level(logging.ERROR, logger="kolophon_server"):
        assert not pipeline.fuehre_aus(A)
    assert time.monotonic() - beginn < 10
    assert "abgebrochen" in caplog.text and not (tmp_path / "x").exists()


# Startet einen Unterprozess wie `uv run` die Pipeline und wartet auf ihn
MIT_UNTERPROZESS = """
import pathlib, signal, subprocess, sys
signal.signal(signal.SIGINT, signal.default_int_handler)  # auch wenn pytest es ignoriert erbt
kind = subprocess.Popen([sys.executable, "-c", "import signal, time; "
                         "signal.signal(signal.SIGINT, signal.default_int_handler); time.sleep(30)"])
pathlib.Path(sys.argv[1], "kind").write_text(str(kind.pid))
kind.wait()
"""


def lebt(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_zu_langer_lauf_nimmt_seine_unterprozesse_mit(tmp_path):
    pipeline = Pipelinestart(
        [sys.executable, "-c", MIT_UNTERPROZESS, "{wurzel}"], tmp_path, zeitgrenze=1)
    assert not pipeline.fuehre_aus(A)
    pid = int((tmp_path / "kind").read_text())
    bis(lambda: not lebt(pid))


def test_abbrechen_beendet_den_lauf_und_verwirft_wartende(tmp_path):
    pipeline = Pipelinestart([sys.executable, "-c", MIT_UNTERPROZESS, "{wurzel}"], tmp_path)
    pipeline.anstossen(A)
    pipeline.anstossen(B)
    bis(lambda: (tmp_path / "kind").exists() and (tmp_path / "kind").read_text())
    pid = int((tmp_path / "kind").read_text())
    (tmp_path / "kind").unlink()
    pipeline.abbrechen()
    assert pipeline.warte(10)
    bis(lambda: not lebt(pid))
    assert not (tmp_path / "kind").exists(), "Der wartende Lauf ist noch gestartet"


@pytest.mark.parametrize("vorher", [None, 0o644], ids=["neu", "vorhanden"])
def test_protokoll_der_laeufe_liest_nur_der_besitzer(tmp_path, vorher):
    ziel = tmp_path / "pipeline.log"
    if vorher:
        ziel.touch()
        ziel.chmod(vorher)
    pipeline = Pipelinestart([sys.executable, "-c", "print('x')"], tmp_path, protokoll=str(ziel))
    assert pipeline.fuehre_aus(A)
    assert ziel.stat().st_mode & 0o777 == 0o600 and ziel.read_text() == "x\n"


# --- Beenden: erst Strg+C, dann SIGKILL ---

# Räumt nach Strg+C noch kurz auf und vermerkt das
RAEUMT_AUF = """
import os, pathlib, signal, sys, time
signal.signal(signal.SIGINT, signal.default_int_handler)
wurzel = pathlib.Path(sys.argv[1])
(wurzel / "pid").write_text(str(os.getpid()))
try:
    time.sleep(60)
except KeyboardInterrupt:
    time.sleep(0.3)
    (wurzel / "sauber").touch()
"""
UEBERHOERT = """
import os, pathlib, signal, sys, time
signal.signal(signal.SIGINT, signal.SIG_IGN)
(pathlib.Path(sys.argv[1]) / "pid").write_text(str(os.getpid()))
time.sleep(60)
"""
# Der direkte Lauf hört auf Strg+C, sein Unterprozess nicht
UNTERPROZESS_UEBERHOERT = """
import pathlib, signal, subprocess, sys, time
signal.signal(signal.SIGINT, signal.default_int_handler)
kind = subprocess.Popen([sys.executable, "-c", "import os, pathlib, signal, sys, time;"
    "signal.signal(signal.SIGINT, signal.SIG_IGN);"
    "pathlib.Path(sys.argv[1], 'pid').write_text(str(os.getpid())); time.sleep(60)", sys.argv[1]])
try:
    time.sleep(60)
except KeyboardInterrupt:
    pass
"""


def beendet(pid) -> bool:
    """Auch ein Prozess, den noch niemand abgeholt hat, ist beendet."""
    try:
        return "State:\tZ" in open(f"/proc/{pid}/status").read()
    except FileNotFoundError:
        return True


def pid_aus(wurzel) -> int:
    bis(lambda: (wurzel / "pid").exists() and (wurzel / "pid").read_text())
    return int((wurzel / "pid").read_text())


def lauf_von(skript, wurzel, **werte):
    return Pipelinestart([sys.executable, "-c", skript, "{wurzel}"], wurzel, **werte)


def test_nach_der_zeitgrenze_kommt_erst_strg_c(tmp_path):
    assert not lauf_von(RAEUMT_AUF, tmp_path, zeitgrenze=5, nachfrist=10).fuehre_aus(A)
    assert (tmp_path / "sauber").exists()


@pytest.mark.parametrize("skript", [UEBERHOERT, UNTERPROZESS_UEBERHOERT],
                         ids=["lauf", "unterprozess"])
def test_wer_strg_c_ueberhoert_wird_beendet(tmp_path, skript):
    beginn = time.monotonic()
    assert not lauf_von(skript, tmp_path, zeitgrenze=5, nachfrist=0.5).fuehre_aus(A)
    assert time.monotonic() - beginn < 15
    pid = pid_aus(tmp_path)
    bis(lambda: beendet(pid))


@pytest.mark.parametrize("skript", [RAEUMT_AUF, UEBERHOERT], ids=["raeumt_auf", "ueberhoert"])
def test_abbrechen_kehrt_erst_nach_dem_ende_des_laufs_zurueck(tmp_path, skript):
    pipeline = lauf_von(skript, tmp_path, nachfrist=1)
    pipeline.anstossen(A)
    pid = pid_aus(tmp_path)
    pipeline.abbrechen()
    assert beendet(pid)
    assert (tmp_path / "sauber").exists() == (skript is RAEUMT_AUF)
    assert pipeline.warte(10)


def test_nach_dem_abbrechen_startet_nichts_mehr(tmp_path):
    """Auch nicht, wenn der Faden seine Sammlung schon geholt hatte."""
    pipeline = lauf_von(UEBERHOERT, tmp_path, nachfrist=0.5)
    pipeline.abbrechen()
    ergebnis = []
    faden = threading.Thread(target=lambda: ergebnis.append(pipeline.fuehre_aus(A)), daemon=True)
    faden.start()
    faden.join(5)
    assert ergebnis == [False] and not (tmp_path / "pid").exists()
