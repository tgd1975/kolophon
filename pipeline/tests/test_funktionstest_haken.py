"""Der Haken des Funktionstests in einem echten Prozess: verweigert er, läuft gar nichts."""
import os
import subprocess
import sys

from hilfen import WURZEL

HAKEN = WURZEL / "lokal" / "src" / "kolophon_lokal" / "funktionstest" / "haken"
# Wie das installierte Programm: Es holt `main` erst nach dem Haken
AUFRUF = ("import sys; from kolophon_pipeline.cli import main; print('lief'); "
          "print(main.__module__)")


def _start(aufruf=AUFRUF, *argumente, **umgebung):
    env = {n: w for n, w in os.environ.items() if not n.startswith(("KOLOPHON_", "SPARK_"))}
    return subprocess.run(
        [sys.executable, "-c", aufruf, *argumente], capture_output=True, text=True, timeout=60,
        env=env | {"PYTHONPATH": str(HAKEN)} | umgebung)


def test_ohne_die_variable_bleibt_alles_wie_es_ist():
    ergebnis = _start()
    assert ergebnis.returncode == 0 and ergebnis.stdout.split() == ["lief", "kolophon_pipeline.cli"]


def test_ausserhalb_der_testumgebung_startet_nichts(tmp_path):
    (tmp_path / "funktionstest.marke").touch()
    ergebnis = _start(KOLOPHON_FUNKTIONSTEST=str(tmp_path), KOLOPHON_KATALOG="kolophon",
                      SPARK_REMOTE="sc://localhost:15002")
    assert ergebnis.returncode == 2 and "lief" not in ergebnis.stdout
    assert "Funktionstest verweigert" in ergebnis.stderr


def test_in_der_testumgebung_greift_der_haken(tmp_path):
    (tmp_path / "funktionstest.marke").touch()
    ergebnis = _start(KOLOPHON_FUNKTIONSTEST=str(tmp_path), KOLOPHON_KATALOG="kolophon_test",
                      SPARK_REMOTE="sc://localhost:15102", MISTRAL_API_KEY="erfunden")
    assert ergebnis.returncode == 0, ergebnis.stderr
    protokoll = (tmp_path / "pipeline.log").read_text()
    assert "Funktionstest: Modell und Kataloge sind nachgestellt" in protokoll


# Was der Haken im Prozess verspricht; die Ausgabe landet in pipeline.log
VERSPRICHT = """
import os, socket, sys
from kolophon_pipeline import cli
print("Schluessel da:", "MISTRAL_API_KEY" in os.environ, flush=True)
anschluss = socket.socket()
anschluss.settimeout(3)  # sonst wartete es ohne die Sperre minutenlang
for versuch in (lambda: socket.getaddrinfo("example.invalid", 443),
                lambda: anschluss.connect(("192.0.2.1", 443))):
    try:
        versuch()
    except OSError as fehler:
        print("abgewiesen:", fehler, flush=True)
print("Ende", cli.main(["lauf", "--sammlung", "probe-a", "--zweck", "aufloesen",
                        "--wurzel", sys.argv[1]]), flush=True)
"""


def test_im_prozess_gibt_es_weder_schluessel_noch_netz_noch_fremde_ordner(tmp_path):
    ordner, fremd = tmp_path / "arbeit", tmp_path / "fremd"
    ordner.mkdir()
    fremd.mkdir()
    (ordner / "funktionstest.marke").touch()
    ergebnis = _start(VERSPRICHT, str(fremd), KOLOPHON_FUNKTIONSTEST=str(ordner),
                      KOLOPHON_KATALOG="kolophon_test", SPARK_REMOTE="sc://localhost:15102",
                      MISTRAL_API_KEY="erfunden")
    assert ergebnis.returncode == 0, ergebnis.stderr
    protokoll = (ordner / "pipeline.log").read_text()
    assert "Schluessel da: False" in protokoll
    assert protokoll.count("abgewiesen: Funktionstest: kein Netz") == 2
    assert "Lauf abgebrochen: Verweigert" in protokoll and "Ende 1" in protokoll
    assert list(fremd.iterdir()) == []
