"""Pipeline-Start: nie zwei Läufe zugleich, und nach einem laufenden folgt genau ein weiterer."""
import logging
import sys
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
notiere(" ".join(["an", *sys.argv[1:4], os.environ["KOLOPHON_SAMMLUNG"], os.environ["KOLOPHON_ZWECK"]]))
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


def test_waehrend_eines_laufs_folgt_genau_ein_weiterer(tmp_path):
    pipeline = Pipelinestart(BEFEHL, tmp_path, protokoll=str(tmp_path / "pipeline.log"))
    pipeline.anstossen(A)
    bis(lambda: zeilen(tmp_path))
    beginn = time.monotonic()
    for _ in range(5):
        pipeline.anstossen(A)
    assert time.monotonic() - beginn < 1, "anstossen wartet nicht auf den Lauf"
    (tmp_path / "frei").touch()
    assert pipeline.warte(10)
    an = "an probe-a probe_a aufloesen probe-a aufloesen"
    assert zeilen(tmp_path) == [an, "aus probe-a", an, "aus probe-a"]
    assert (tmp_path / "pipeline.log").read_text().count("Ausgabe des Laufs") == 2


def test_sammlungen_laufen_nacheinander(tmp_path):
    pipeline = Pipelinestart(BEFEHL, tmp_path)
    pipeline.anstossen(A)
    pipeline.anstossen(B)
    (tmp_path / "frei").touch()
    assert pipeline.warte(10)
    assert [z.split()[:2] for z in zeilen(tmp_path)] == [
        ["an", "probe-a"], ["aus", "probe-a"], ["an", "regal"], ["aus", "regal"]]


def test_nach_dem_ende_geht_es_wieder(tmp_path):
    (tmp_path / "frei").touch()
    pipeline = Pipelinestart(BEFEHL, tmp_path)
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
