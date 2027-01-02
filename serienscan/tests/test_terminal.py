"""Das Terminal wird geschlossen: Was `--alles` gestartet hat, endet trotzdem.

Echt sind hier das Programm, das Terminal (PTY) und die Prozesse; Umgebung und Server sind Attrappen.
"""
import os
import select
import signal
import socket
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

KIND = """
    import fcntl, functools, sys, termios
    from kolophon_serienscan import alles, cli
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)  # dieses Terminal gehört jetzt dem Programm
    ordner = sys.argv[1]
    alles._LOKAL = [sys.executable, ordner + "/lokal.py", ordner]
    alles._SERVER = f'exec "{sys.executable}" "{ordner}/server.py" "{ordner}" "$2"'
    alles.Dienste = functools.partial(alles.Dienste, aktiv=lambda name: False)
    sys.exit(cli.main(sys.argv[2:]))
"""

LOKAL = """
    import pathlib, sys
    ordner, was = pathlib.Path(sys.argv[1]), sys.argv[2]
    with (ordner / "befehle").open("a") as datei:
        datei.write(was + "\\n")
    if was == "status":
        print("  spark         127.0.0.1:15002  gestoppt")
        sys.exit(1)
    print("Beendet: spark" if was == "stop" else "Starte")
"""

SERVER = """
    import http.server, os, pathlib, sys
    class Antwort(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(503)
            self.end_headers()
        do_POST = do_GET
        def log_message(self, *teile):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[2])), Antwort)
    (pathlib.Path(sys.argv[1]) / "server.pid").write_text(str(os.getpid()))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
"""


def _freier_port() -> int:
    with socket.socket() as stecker:
        stecker.bind(("127.0.0.1", 0))
        return stecker.getsockname()[1]


def _lebt(pid: int) -> bool:
    try:
        stand = Path(f"/proc/{pid}/stat").read_text()
    except FileNotFoundError:
        return False
    return stand.rsplit(")", 1)[1].split()[0] != "Z"


def _lies_bis(griff: int, wort: bytes, sekunden: float) -> bytes:
    gelesen, ende = b"", time.monotonic() + sekunden
    while wort not in gelesen:
        assert time.monotonic() < ende, gelesen.decode(errors="replace")
        if select.select([griff], [], [], 0.2)[0]:
            try:
                gelesen += os.read(griff, 4096)
            except OSError:
                pytest.fail(gelesen.decode(errors="replace"))
    return gelesen


@pytest.mark.parametrize("schliesse", ["terminal", "sigterm"])
def test_beim_schliessen_endet_das_gestartete(tmp_path, schliesse):
    for name, text in (("kind.py", KIND), ("lokal.py", LOKAL), ("server.py", SERVER)):
        (tmp_path / name).write_text(textwrap.dedent(text))
    schluessel = tmp_path / "schluessel"
    schluessel.write_text("erfunden")
    schluessel.chmod(0o600)
    port = _freier_port()
    umgebung = {n: w for n, w in os.environ.items() if not n.startswith("KOLOPHON_")}
    haupt, neben = os.openpty()
    kind = subprocess.Popen(
        [sys.executable, str(tmp_path / "kind.py"), str(tmp_path), "--alles", "--kein-browser",
         "--server", f"http://127.0.0.1:{port}", "--port", str(_freier_port()),
         "--daten", str(tmp_path / "daten"), "--schluesseldatei", str(schluessel)],
        stdin=neben, stdout=neben, stderr=neben, start_new_session=True, env=umgebung)
    os.close(neben)
    server = None
    try:
        _lies_bis(haupt, b"Beenden mit Strg+C.", 60)
        server = int((tmp_path / "server.pid").read_text())
        time.sleep(1)  # die Seite läuft
        if schliesse == "terminal":
            os.close(haupt)  # wie das Fenster zumachen: SIGHUP, und jede Ausgabe wirft
            haupt = None
        else:
            kind.send_signal(signal.SIGTERM)
        kind.wait(60)
        assert not _lebt(server)
        assert (tmp_path / "befehle").read_text().split() == ["status", "start", "stop"]
    finally:
        if haupt is not None:
            os.close(haupt)
        if kind.poll() is None:
            kind.kill()
        if server and _lebt(server):
            os.kill(server, signal.SIGKILL)
