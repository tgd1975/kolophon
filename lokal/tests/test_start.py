"""start() und stop() mit Attrappen: halber Start, Ergänzen, Sperre, Ordner."""
import stat
import subprocess
import sys
import threading
import time
from dataclasses import replace

import pytest

from kolophon_lokal import cli, dienste, docker, prozess, spark, voraussetzungen

DIENSTE = ["kolophon-test-unitycatalog", "kolophon-test-postgres"]


def test_halber_start_beendet_spark_nennt_stop_und_stop_raeumt_auf(e, attrappe, monkeypatch):
    def scheitert(e):
        raise RuntimeError("Katalog antwortet nicht")

    monkeypatch.setattr(spark, "abfrage", scheitert)
    with pytest.raises(dienste.StartFehler, match="kolophon-lokal stop") as fehler:
        dienste.start(e)
    assert "Katalog antwortet nicht" in str(fehler.value)
    assert attrappe.server[0].wait(timeout=5) != 0
    assert prozess.laufend(e.spark_pidfile) is None
    assert sorted(attrappe.docker.container) == sorted(DIENSTE)
    assert dienste.stop(e) == ["postgres", "unitycatalog"]
    assert attrappe.docker.container == {} and attrappe.docker.netze == {}


def test_abgestuerzter_server_wird_gemeldet(e, attrappe, monkeypatch):
    monkeypatch.setattr(dienste, "_port_offen", lambda port: False)
    starte = spark.starte

    def stirbt(e, jars, java):
        server = starte(e, jars, java)
        server.kill()
        server.wait()
        return server

    monkeypatch.setattr(spark, "starte", stirbt)
    with pytest.raises(dienste.StartFehler, match="hat sich beendet.*kolophon-lokal stop"):
        dienste.start(e)


@pytest.mark.parametrize("abgestuerzt, grund", [(True, "hat sich beendet"), (False, "antwortet nach 0.2 s nicht")])
def test_warte_erkennt_absturz_und_frist(abgestuerzt, grund):
    beginn = time.monotonic()
    with pytest.raises(dienste.StartFehler, match=grund):
        dienste._warte("Dienst", lambda: False, lambda: abgestuerzt, lambda: "Protokoll", 0.2)
    assert time.monotonic() - beginn < 3


def test_doppelstart_wartet_und_startet_spark_nur_einmal(e, attrappe, monkeypatch):
    starte = spark.starte

    def langsam(e, jars, java):
        server = starte(e, jars, java)
        time.sleep(0.5)
        return server

    monkeypatch.setattr(spark, "starte", langsam)
    zweite = [threading.Thread(target=dienste.start, args=(e,)) for _ in range(2)]
    for t in zweite:
        t.start()
    for t in zweite:
        t.join(timeout=30)
    assert len(attrappe.server) == 1
    assert attrappe.docker.gestartet() == DIENSTE


def test_sperre_gilt_auch_zwischen_programmen(e):
    versuch = ("import fcntl, sys\nwith open(sys.argv[1], 'w') as f:\n"
               "    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)\n")
    with dienste._sperre(e):
        lauf = subprocess.run([sys.executable, "-c", versuch, str(e.laufzeit / "sperre")], capture_output=True)
        assert lauf.returncode != 0 and b"BlockingIOError" in lauf.stderr


def test_start_ergaenzt_nur_den_fehlenden_dienst(e, attrappe):
    dienste.start(e)
    del attrappe.docker.container["kolophon-test-postgres"]
    attrappe.docker.befehle.clear()
    dienste.start(e)
    assert attrappe.docker.gestartet() == ["kolophon-test-postgres"]
    assert not [b for b in attrappe.docker.befehle if b[0] in ("stop", "rm")]
    assert len(attrappe.server) == 1


def test_eigener_container_auf_falschem_port_wird_ersetzt(e, attrappe):
    dienste.start(e)
    anders = replace(e, pg_port=e.pg_port + 1)
    attrappe.docker.befehle.clear()
    dienste.start(anders)
    befehle = [b[0] for b in attrappe.docker.befehle if b[0] in ("stop", "rm", "run")]
    assert befehle == ["stop", "rm", "run"]
    assert attrappe.docker.gestartet() == ["kolophon-test-postgres"]


def test_datenordner_und_protokolle_nur_fuer_den_aufrufer(e, attrappe):
    e.logs.mkdir(parents=True)
    e.logs.chmod(0o755)
    dienste.start(e)
    for ordner in (e.datenordner, e.logs):
        assert stat.S_IMODE(ordner.stat().st_mode) == 0o700, ordner


@pytest.mark.parametrize("feld", ["wurzel", "konfig"])
def test_ordner_im_git_verzeichnis_muss_ausgeschlossen_sein(e, attrappe, tmp_path, feld):
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    drin = replace(e, **{feld: repo / "ablage"})
    with pytest.raises(dienste.StartFehler, match="nicht ausgeschlossen"):
        dienste.start(drin)
    assert not (repo / "ablage").exists() and not attrappe.server and not attrappe.docker.gestartet()
    (repo / ".gitignore").write_text("/ablage/\n")
    dienste.start(drin)


def test_docker_antwortet_nicht_status_und_stop_melden_das(e, attrappe, monkeypatch, capsys):
    dienste.start(e)
    attrappe.docker.kaputt = "Cannot connect to the Docker daemon"
    with pytest.raises(docker.DockerFehler, match="Cannot connect"):
        dienste.status(e)
    with pytest.raises(docker.DockerFehler, match="Cannot connect"):
        dienste.stop(e)
    assert attrappe.server[0].wait(timeout=5) != 0, "der eigene Spark-Prozess wird trotzdem beendet"
    assert (e.laufzeit / "verbindung.env").exists()
    for name, ordner in (("KOLOPHON_DATA", e.wurzel), ("KOLOPHON_CACHE", e.cache), ("KOLOPHON_CONFIG", e.konfig)):
        monkeypatch.setenv(name, str(ordner))
    for befehl in ("status", "stop"):
        assert cli.main([befehl]) == 2
        assert "Cannot connect" in capsys.readouterr().err


def test_fehlendes_programm_docker_ist_ein_dockerfehler(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(docker.DockerFehler, match="docker"):
        docker.untersuche("kolophon-test-postgres")


def test_eine_meldung_der_vorpruefung_verhindert_den_start(e, attrappe, monkeypatch):
    monkeypatch.setattr(voraussetzungen, "pruefe_speicher", lambda: "zu wenig Speicher")
    with pytest.raises(dienste.StartFehler, match="zu wenig Speicher"):
        dienste.start(e)
    assert attrappe.server == [] and attrappe.docker.container == {}


def test_fremder_auf_ipv6_verhindert_den_start_auch_bei_laufendem_spark(e, attrappe, monkeypatch):
    dienste.start(e)

    def belegt(port, einstellung, adressen=("127.0.0.1", "::1")):
        return "Port ist belegt (::1)" if port == e.spark_port and "::1" in adressen else None

    monkeypatch.setattr(voraussetzungen, "pruefe_port", belegt)
    with pytest.raises(dienste.StartFehler, match="belegt"):
        dienste.start(e)
