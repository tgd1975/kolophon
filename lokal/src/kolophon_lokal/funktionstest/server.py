"""Der echte Server als eigener Prozess, und die Läufe, die er startet."""
import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

from .haken_pipeline import LAEUFE
from .umgebung import REPOSITORY

_LAUF_HOECHSTENS = 1200


def freier_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _kinder(pid: int) -> list[int]:
    gefunden = []
    for ordner in Path("/proc").iterdir():
        if ordner.name.isdigit():
            try:
                felder = (ordner / "stat").read_text().rpartition(")")[2].split()
            except OSError:
                continue
            if int(felder[1]) == pid and felder[0] != "Z":
                gefunden.append(int(ordner.name))
    return gefunden


def lebt(pid: int) -> bool:
    try:
        return (Path("/proc") / str(pid) / "stat").read_text().rpartition(")")[2].split()[0] != "Z"
    except OSError:
        return False


class Server:
    def __init__(self, arbeitsordner: Path):
        self.ordner = arbeitsordner
        self.port = freier_port()
        self.prozess: subprocess.Popen | None = None

    def start(self, umgebung: dict[str, str]) -> None:
        with (self.ordner / "server.log").open("ab") as protokoll:
            self.prozess = subprocess.Popen(
                [sys.executable, "-m", "kolophon_server.cli", "start",
                 "--anmeldung", "geraeteschluessel", "--port", str(self.port)],
                env=umgebung, cwd=REPOSITORY, stdin=subprocess.DEVNULL, stdout=protokoll,
                stderr=protokoll, start_new_session=True)
        ende = time.monotonic() + 120
        while True:
            self._pruefe_leben()
            verbindung = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            try:
                verbindung.request("GET", "/v1/info")
                verbindung.getresponse().read()
                return
            except OSError:
                if time.monotonic() > ende:
                    raise RuntimeError("Der Server antwortet nicht (server.log).") from None
                time.sleep(0.5)
            finally:
                verbindung.close()

    def _pruefe_leben(self) -> None:
        if self.prozess.poll() is not None:
            raise RuntimeError(f"Der Server ist zu Ende, Ergebnis {self.prozess.returncode} "
                               "(server.log).")

    def toeten(self) -> None:
        """Wie ein Stromausfall für den Server: ohne Gelegenheit zum Aufräumen."""
        self.prozess.kill()
        self.prozess.wait()

    def beenden(self) -> int:
        """SIGTERM, wie beim Herunterfahren."""
        self.prozess.send_signal(signal.SIGTERM)
        try:
            return self.prozess.wait(120)
        except subprocess.TimeoutExpired:
            self.prozess.kill()
            return self.prozess.wait()

    def aufraeumen(self) -> None:
        """Am Ende: nur selbst Gestartetes, Server samt laufender Pipeline."""
        if self.prozess is None:
            return
        gruppen = [os.getpgid(k) for k in _kinder(self.prozess.pid) if lebt(k)]
        if self.prozess.poll() is None:
            self.beenden()
        for gruppe in gruppen:
            try:
                os.killpg(gruppe, signal.SIGKILL)
            except ProcessLookupError:
                pass

    # --- Läufe der Pipeline, wie der Haken sie vermerkt ---

    def laeufe(self) -> list[dict]:
        datei = self.ordner / LAEUFE
        if not datei.exists():
            return []
        return [json.loads(z) for z in datei.read_text(encoding="utf-8").splitlines()]

    def anzahl_laeufe(self) -> int:
        return sum(z["art"] == "start" for z in self.laeufe())

    def warte_auf_ruhe(self, seit: int) -> list[dict]:
        """Bis seit `seit` mindestens ein Lauf begann und keiner mehr läuft. Liefert je neuem Lauf
        sein Ende; ohne Ende (abgeschossen) ist `code` None."""
        ende, ruhig = time.monotonic() + _LAUF_HOECHSTENS, 0
        while ruhig < 4:
            self._pruefe_leben()
            if time.monotonic() > ende:
                raise RuntimeError("Die Läufe der Pipeline enden nicht (pipeline.log).")
            time.sleep(0.5)
            neu = self.anzahl_laeufe() > seit and not _kinder(self.prozess.pid)
            ruhig = ruhig + 1 if neu else 0
        return self.ergebnisse(seit)

    def ergebnisse(self, seit: int) -> list[dict]:
        zeilen = self.laeufe()
        starts = [z for z in zeilen if z["art"] == "start"][seit:]
        enden = {z["pid"]: z for z in zeilen if z["art"] == "ende"}
        return [{**s, **{n: enden.get(s["pid"], {}).get(n) for n in ("code", "modell", "kataloge")}}
                for s in starts]

    def warte_auf_halt(self) -> int:
        """Bis ein Lauf am Modell stehen bleibt; liefert seine Prozesskennung."""
        datei, ende = self.ordner / "haelt", time.monotonic() + _LAUF_HOECHSTENS
        while not (datei.exists() and datei.read_text()):
            self._pruefe_leben()
            if time.monotonic() > ende:
                raise RuntimeError("Kein Lauf hielt an (pipeline.log).")
            time.sleep(0.5)
        pid = int(datei.read_text())
        datei.unlink()
        return pid
