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
import pathlib, sys, types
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
    time.sleep(0.5)
    (ordner / "sauber").touch()
'''
pipeline = Pipelinestart([sys.executable, "-c", LAUF, "{wurzel}"], ordner, nachfrist=10)
cli.baue_dienste = lambda args: types.SimpleNamespace(einstellungen=Einstellungen(), pipeline=pipeline)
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


@pytest.mark.parametrize("zeichen", [signal.SIGTERM, signal.SIGINT], ids=["sigterm", "strg_c"])
def test_der_server_beendet_den_lauf_bevor_er_geht(tmp_path, zeichen):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = subprocess.Popen([sys.executable, "-c", SERVER, str(tmp_path), str(port)],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              start_new_session=True)
    pid = None
    try:
        bis(lambda: (tmp_path / "pid").exists() and (tmp_path / "pid").read_text() and nimmt_an(port))
        pid = int((tmp_path / "pid").read_text())
        server.send_signal(zeichen)
        ausgabe, _ = server.communicate(timeout=20)
        assert (tmp_path / "sauber").exists(), "der Server ging, ohne den Lauf zu beenden"
        assert server.returncode == 0 and "Traceback" not in ausgabe, ausgabe
    finally:
        if server.poll() is None:
            server.kill()
            server.wait()
        if pid and (tmp_path / "sauber").exists() is False:
            try:
                os.kill(pid, signal.SIGKILL)  # nur den selbst gestarteten Lauf
            except ProcessLookupError:
                pass
