"""SIGTERM und Strg+C am Server: Der laufende Lauf der Pipeline endet mit, sauber und bevor der
Server weg ist."""
import os
import signal
import socket
import subprocess
import sys
import time

import pytest

# Ein Server ohne Dienste, mit einem echten Lauf, der beim Start angestoßen wird
SERVER = """
import asyncio, pathlib, sys, types
from kolophon_server import cli
from kolophon_server.einstellungen import Einstellungen
from kolophon_server.pipeline import Pipelinestart
from kolophon_server.speicher import Sammlung

ordner, port = pathlib.Path(sys.argv[1]), sys.argv[2]
LAUF = '''
import os, pathlib, signal, sys, time
signal.signal(signal.SIGINT, signal.default_int_handler)
ordner = pathlib.Path(sys.argv[1])
(ordner / "pid").write_text(str(os.getpid()))
try:
    time.sleep(60)
except KeyboardInterrupt:
    (ordner / "strg_c").touch()
    time.sleep(1)
    (ordner / "sauber").touch()
'''
pipeline = Pipelinestart([sys.executable, "-c", LAUF, "{wurzel}"], ordner, nachfrist=10)
werte = Einstellungen(**({"beenden_sekunden": 1} if "haengt" in sys.argv else {}))
cli.baue_dienste = lambda args: types.SimpleNamespace(einstellungen=werte, pipeline=pipeline)

async def haengt(scope, receive, send):  # eine Anfrage, die nie fertig wird
    if scope["type"] == "lifespan":
        while True:
            nachricht = await receive()
            await send({"type": nachricht["type"] + ".complete"})
            if nachricht["type"] == "lifespan.shutdown":
                return
    (ordner / "anfrage").touch()
    await asyncio.sleep(3600)

if "haengt" in sys.argv:
    cli.create_app = lambda dienste, anmeldung: haengt
cli.bereite_start_vor = lambda dienste: pipeline.anstossen(Sammlung("probe-a", "A", "aufloesen"))
sys.exit(cli.main(["start", "--anmeldung", "geraeteschluessel", "--port", port]))
"""


def bis(bedingung, sekunden=20):
    ende = time.monotonic() + sekunden
    while not bedingung():
        assert time.monotonic() < ende
        time.sleep(0.02)


def nimmt_an(port) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) == 0


@pytest.fixture
def starte(tmp_path):
    """Startet den Server samt Lauf und räumt nur das Selbstgestartete wieder weg."""
    gestartet = []

    def starte(*mehr):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        server = subprocess.Popen(
            [sys.executable, "-c", SERVER, str(tmp_path), str(port), *mehr],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
        gestartet.append(server)
        bis(lambda: (tmp_path / "pid").exists() and (tmp_path / "pid").read_text() and nimmt_an(port))
        return server, port

    yield starte
    for server in gestartet:
        if server.poll() is None:
            server.kill()
            server.wait()
    if (tmp_path / "pid").exists() and not (tmp_path / "sauber").exists():
        try:
            os.kill(int((tmp_path / "pid").read_text()), signal.SIGKILL)  # nur den eigenen Lauf
        except ProcessLookupError:
            pass


@pytest.mark.parametrize("zeichen", [signal.SIGTERM, signal.SIGINT], ids=["sigterm", "strg_c"])
def test_der_server_beendet_den_lauf_bevor_er_geht(tmp_path, starte, zeichen):
    server, _ = starte()
    server.send_signal(zeichen)
    ausgabe, _ = server.communicate(timeout=20)
    assert (tmp_path / "sauber").exists(), "der Server ging, ohne den Lauf zu beenden"
    assert server.returncode == 0 and "Traceback" not in ausgabe, ausgabe


def test_ein_zweites_sigterm_bricht_das_aufraeumen_nicht_ab(tmp_path, starte):
    server, _ = starte()
    server.send_signal(signal.SIGTERM)
    bis(lambda: (tmp_path / "strg_c").exists())  # der Server wartet jetzt auf den Lauf
    server.send_signal(signal.SIGTERM)
    ausgabe, _ = server.communicate(timeout=20)
    assert (tmp_path / "sauber").exists() and server.returncode == 0, ausgabe


def test_eine_haengende_anfrage_haelt_das_beenden_nicht_auf(tmp_path, starte):
    server, port = starte("haengt")
    with socket.create_connection(("127.0.0.1", port), 5) as verbindung:
        verbindung.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
        bis(lambda: (tmp_path / "anfrage").exists())
        beginn = time.monotonic()
        server.send_signal(signal.SIGTERM)
        ausgabe, _ = server.communicate(timeout=15)
    assert time.monotonic() - beginn < 10
    assert (tmp_path / "sauber").exists() and server.returncode == 0, ausgabe
