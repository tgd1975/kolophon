"""Strg+C, wie es der Server beim Beenden schickt: Ende 130 ohne Traceback."""
import signal
import subprocess
import sys
import time

# Der Lauf selbst ist durch Warten ersetzt; die Befehlszeile ist die echte
LAUF = """
import pathlib, sys, time
from kolophon_pipeline import cli

def wartet(args):
    pathlib.Path(sys.argv[1]).touch()
    time.sleep(30)
    return 0

cli._ausfuehren = wartet
sys.exit(cli.main(["lauf", "--sammlung", "probe", "--zweck", "aufloesen"]))
"""


def test_strg_c_endet_mit_130_ohne_traceback(tmp_path):
    bereit = tmp_path / "bereit"
    # Wie aus einem Hintergrundprozess geerbt: Strg+C ist beim Start abgestellt
    lauf = subprocess.Popen(
        [sys.executable, "-c", LAUF, str(bereit)], stderr=subprocess.PIPE, text=True,
        preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_IGN), start_new_session=True)
    try:
        ende = time.monotonic() + 20
        while not bereit.exists():
            assert lauf.poll() is None and time.monotonic() < ende
            time.sleep(0.02)
        lauf.send_signal(signal.SIGINT)
        _, ausgabe = lauf.communicate(timeout=10)
    finally:
        if lauf.poll() is None:
            lauf.kill()
            lauf.wait()
    assert lauf.returncode == 130, ausgabe
    assert "Traceback" not in ausgabe and "Lauf beendet (Strg+C)" in ausgabe
