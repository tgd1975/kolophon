import json
import os
import subprocess
import sys

import pytest

from kolophon_lokal import prozess

SCHLAFEN = [sys.executable, "-c", "import time; time.sleep(60)", "kolophon-test-spark"]


@pytest.fixture
def kind():
    p = subprocess.Popen(SCHLAFEN, start_new_session=True)
    yield p
    p.kill()
    p.wait()


def test_beendet_den_gemerkten_prozess(tmp_path, kind):
    datei = tmp_path / "spark.json"
    prozess.merke(datei, kind.pid, "kolophon-test-spark")
    assert prozess.laufend(datei) == kind.pid
    assert prozess.beende(datei) is True
    assert kind.wait(timeout=5) != 0
    assert not datei.exists()


@pytest.mark.parametrize("feld, wert", [("startzeit", 1), ("kennung", "kolophon-echt-spark"), ("boot", "anderer")])
def test_fremder_prozess_bleibt_unberuehrt(tmp_path, kind, feld, wert):
    datei = tmp_path / "spark.json"
    prozess.merke(datei, kind.pid, "kolophon-test-spark")
    daten = json.loads(datei.read_text())
    daten[feld] = wert
    datei.write_text(json.dumps(daten))
    assert prozess.laufend(datei) is None
    assert prozess.beende(datei) is False
    assert kind.poll() is None
    os.kill(kind.pid, 0)


def test_beendeter_prozess_gilt_nicht_als_laufend(tmp_path, kind):
    datei = tmp_path / "spark.json"
    prozess.merke(datei, kind.pid, "kolophon-test-spark")
    kind.kill()
    kind.wait()
    assert prozess.laufend(datei) is None


def test_ohne_datei_laeuft_nichts(tmp_path):
    assert prozess.laufend(tmp_path / "fehlt.json") is None
    assert prozess.beende(tmp_path / "fehlt.json") is False
