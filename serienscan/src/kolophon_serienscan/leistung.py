"""Hält das Energieprofil des Notebooks, solange die Kamera läuft: Sonst drosselt es beim Lesen."""
import os
import signal
import subprocess
from collections.abc import Callable


class Leistung:
    def __init__(self, profil: str, starte: Callable[..., subprocess.Popen] = subprocess.Popen):
        """`profil`: wie bei `powerprofilesctl`, leer lässt alles, wie es ist."""
        self._profil, self._starte = profil, starte
        self._halter: subprocess.Popen | None = None

    def an(self) -> None:
        if not self._profil or self._halter:
            return
        # Das Profil gilt, solange der Befehl dahinter läuft. `tail` endet mit diesem Programm, also
        # gilt danach auch nach einem Abbruch wieder das vorige
        befehl = ["powerprofilesctl", "launch", "-p", self._profil, "-r", "Bücher scannen", "-i", "kolophon",
                  "tail", f"--pid={os.getpid()}", "-f", "/dev/null"]
        try:
            self._halter = self._starte(
                befehl, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=True)
        except OSError:
            pass  # gibt es nicht auf jedem Rechner, dann geht es ohne

    def aus(self) -> None:
        halter, self._halter = self._halter, None
        if not halter:
            return
        try:
            os.killpg(halter.pid, signal.SIGTERM)  # eigene Gruppe: auch `tail`
        except ProcessLookupError:
            pass  # schon zu Ende, etwa weil es das Profil nicht gibt
        try:
            halter.wait(2)
        except subprocess.TimeoutExpired:
            pass  # endet spätestens mit diesem Programm
