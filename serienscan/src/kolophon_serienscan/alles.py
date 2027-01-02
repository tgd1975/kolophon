"""Ein Befehl für alles (`--alles`): lokale Umgebung und Server starten, falls sie nicht laufen.

Beendet wird nur, was hier gestartet wurde. Was schon läuft, von Hand oder als Benutzerdienst
`kolophon-umgebung` und `kolophon-server` (Dauerbetrieb), wird nur benützt. Umgebung und Server
werden über ihre Befehle bedient, nicht eingebunden: Mit dem Server spricht der Serien-Scan weiter
nur über den Vertrag.
"""
import contextlib
import os
import re
import shlex
import signal
import socket
import subprocess
import time
from pathlib import Path

from .einstellungen import WURZEL

_LOKAL = ["uv", "run", "--project", "lokal", "--frozen", "kolophon-lokal"]
# `status --env` verweist auf die Dateien mit den Geheimnissen: Erst die Shell liest sie, nur für den Server
_SERVER = ('zeilen=$(uv run --project lokal --frozen kolophon-lokal status --env --umgebung "$1") && '
           'eval "$zeilen" && exec uv run --project server --frozen kolophon-server start '
           '--anmeldung geraeteschluessel --port "$2"')
# Eine Zeile je Dienst in `kolophon-lokal status`
_ZUSTAND = re.compile(r"^ +\S+ +127\.0\.0\.1:\d+ +(.+)$", re.MULTILINE)
_STEHT = {"gestoppt", "Container angehalten"}  # angehalten: Rest eines früheren Laufs
# Was bei einem Server den Bestand nennt; nichts davon ist geheim
_NACHWEIS = ("KOLOPHON_KATALOG", "KOLOPHON_BILDER", "PGHOST", "PGPORT", "PGDATABASE", "SPARK_REMOTE")
# /proc/net/tcp*: die Adressen, unter denen 127.0.0.1 erreicht wird
_LAUSCHT_AN = (("/proc/net/tcp", ("0100007F", "00000000")), ("/proc/net/tcp6", ("0" * 32,)))
_WARTEN_SEKUNDEN = 600  # der erste Start lädt Pakete
_ENDE = ((signal.SIGINT, 90), (signal.SIGTERM, 15), (signal.SIGKILL, 5))  # der Server hält Bezahltes noch fest


class StartFehler(Exception):
    pass


def _lauscht(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=2):
            return True
    except OSError:
        return False


def _umgebung_am_port(port: int) -> list[dict]:
    """Je eigenem Prozess, der an 127.0.0.1:port lauscht, die Variablen, die seinen Bestand nennen."""
    sockets = set()
    for tabelle, adressen in _LAUSCHT_AN:
        try:
            zeilen = Path(tabelle).read_text().splitlines()[1:]
        except OSError:
            continue
        for felder in (zeile.split() for zeile in zeilen):
            adresse, _, nummer = felder[1].partition(":")
            if felder[3] == "0A" and int(nummer, 16) == port and adresse in adressen:  # 0A: lauscht
                sockets.add(f"socket:[{felder[9]}]")
    gefunden = []
    for prozess in Path("/proc").glob("[0-9]*") if sockets else ():
        try:
            if not any(os.readlink(griff) in sockets for griff in (prozess / "fd").iterdir()):
                continue
            variablen = (prozess / "environ").read_bytes().decode(errors="replace")
        except OSError:  # fremd oder schon weg
            continue
        paare = (zeile.partition("=") for zeile in variablen.split("\0"))
        gefunden.append({name: wert for name, _, wert in paare if name in _NACHWEIS})
    return gefunden


def _dienst_aktiv(name: str) -> bool:
    """Ob systemd den Benutzerdienst führt, auch während er noch startet."""
    try:
        lauf = subprocess.run(["systemctl", "--user", "is-active", name], capture_output=True, text=True,
                              timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return lauf.stdout.strip() in ("active", "activating", "reloading")


def _fremde_umgebung() -> dict:
    """Ohne die eigene virtuelle Umgebung: Jeder Befehl hier bringt seine mit."""
    return {name: wert for name, wert in os.environ.items() if name != "VIRTUAL_ENV"}


class Dienste:
    def __init__(self, umgebung: str, port: int, protokoll: Path, *, genannt: bool = False,
                 lauf=subprocess.run, starte=subprocess.Popen, lauscht=_lauscht, aktiv=_dienst_aktiv,
                 umgebung_am_port=_umgebung_am_port, gruppe=os.killpg, schlafe=time.sleep,
                 uhr=time.monotonic, melde=lambda text: print(text, flush=True)):
        """`genannt`: Die Umgebung wurde ausdrücklich verlangt. Dann wird ein laufender Server nur
        benützt, wenn er nachweislich zu ihr gehört."""
        self._umgebung, self._port, self._protokoll = umgebung, port, protokoll
        self._genannt, self._am_port = genannt, umgebung_am_port
        self._lauf, self._starte, self._lauscht, self._aktiv = lauf, starte, lauscht, aktiv
        self._gruppe, self._schlafe, self._uhr, self._melde = gruppe, schlafe, uhr, melde
        self._server = None  # nur der hier gestartete
        self._eigene_umgebung = False

    def _sage(self, text: str) -> None:
        """Eine Meldung, die nicht mehr hinausgeht, hält nichts auf."""
        with contextlib.suppress(OSError):
            self._melde(text)

    def _lokal(self, *befehl: str, **kw):
        return self._lauf([*_LOKAL, *befehl, "--umgebung", self._umgebung], cwd=WURZEL,
                          env=_fremde_umgebung(), **kw)

    def _dienst(self, name: str) -> bool:
        """Ob der Dauerbetrieb das führt. Er hat den echten Bestand, für die Testumgebung zählt er nicht."""
        return self._umgebung == "echt" and self._aktiv(name)

    def _gehoert_zur_umgebung(self) -> bool:
        """Ob jeder Prozess am Port dieselben Angaben zum Bestand hat wie die genannte Umgebung."""
        zeilen = self._lokal("status", "--env", capture_output=True, text=True)
        soll = {}
        for zeile in zeilen.stdout.splitlines():
            name, _, wert = zeile.removeprefix("export ").partition("=")
            if name in _NACHWEIS:
                soll[name] = " ".join(shlex.split(wert))
        am_port = self._am_port(self._port)
        return len(soll) == len(_NACHWEIS) and bool(am_port) and all(ist == soll for ist in am_port)

    def starte(self) -> None:
        if self._lauscht(self._port):
            if self._genannt and not self._gehoert_zur_umgebung():
                raise StartFehler(
                    f"An Port {self._port} läuft schon ein Server, und er gehört nicht nachweislich zur "
                    f"Umgebung {self._umgebung}. Nichts wird gestartet. Mit --server einen anderen Port "
                    "nennen, oder --umgebung weglassen, um ihn zu benützen.")
            self._sage(f"An Port {self._port} läuft schon ein Server. Er wird nur benützt, nicht beendet.")
            return
        if self._dienst("kolophon-server"):
            if self._genannt:
                raise StartFehler(
                    "Der Dienst kolophon-server ist da, antwortet aber noch nicht: Ob er zur Umgebung "
                    f"{self._umgebung} gehört, lässt sich nicht prüfen. Später noch einmal, oder --umgebung "
                    "weglassen.")
            self._sage("Der Dienst kolophon-server ist da. Warte auf ihn; beendet wird er nicht.")
            self._warte(lambda: self._lauscht(self._port),
                        "Er antwortet nicht: journalctl --user -u kolophon-server")
            return
        self._starte_umgebung()
        self._starte_server()

    def _starte_umgebung(self) -> None:
        if self._dienst("kolophon-umgebung"):
            self._sage("Die Umgebung führt der Dienst kolophon-umgebung. Warte auf ihn.")
            self._warte(lambda: self._lokal("status", capture_output=True, text=True).returncode == 0,
                        "Er wird nicht fertig: journalctl --user -u kolophon-umgebung")
            return
        status = self._lokal("status", capture_output=True, text=True)
        if status.returncode == 0:
            self._sage("Die Umgebung läuft schon und bleibt danach laufen.")
            return
        zustaende = _ZUSTAND.findall(status.stdout)
        # Vor dem Start gemerkt, damit auch ein halber Start aufgeräumt wird. Im Zweifel bleibt sie
        self._eigene_umgebung = bool(zustaende) and set(zustaende) <= _STEHT
        self._sage(f"Starte die Umgebung {self._umgebung} …")
        if self._lokal("start").returncode != 0:
            raise StartFehler(f"Die Umgebung {self._umgebung} ist nicht gestartet, die Ursache steht oben.")

    def _starte_server(self) -> None:
        self._sage(f"Starte den Server. Er schreibt nach {self._protokoll} …")
        with open(os.open(self._protokoll, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as log:
            # Eigene Gruppe: Strg+C im Terminal trifft ihn nicht, beendet wird er geordnet danach
            self._server = self._starte(
                ["bash", "-c", _SERVER, "bash", self._umgebung, str(self._port)], cwd=WURZEL,
                env=_fremde_umgebung(), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                start_new_session=True)
        self._warte(lambda: self._lauscht(self._port), f"Siehe {self._protokoll}", self._server)
        if self._genannt and not self._gehoert_zur_umgebung():  # inzwischen ein anderer am selben Port?
            raise StartFehler(
                f"An Port {self._port} antwortet ein Server, der nicht nachweislich zur Umgebung "
                f"{self._umgebung} gehört. Der hier gestartete Server wird wieder beendet; die Umgebung "
                "bleibt, solange ein anderer Server am Port ist.")

    def _warte(self, fertig, hinweis: str, prozess=None) -> None:
        ende = self._uhr() + _WARTEN_SEKUNDEN
        while not fertig():
            if (prozess and prozess.poll() is not None) or self._uhr() > ende:
                raise StartFehler(f"Nicht bereit geworden. {hinweis}")
            self._schlafe(1)

    def _laeuft_noch(self) -> bool:
        """Die ganze Gruppe: `uv` kann vor dem Server enden."""
        self._server.poll()
        try:
            self._gruppe(self._server.pid, 0)
        except ProcessLookupError:
            return False
        return True

    def _beende_server(self) -> None:
        for nummer, frist in _ENDE:
            if not self._laeuft_noch():
                break
            try:
                self._gruppe(self._server.pid, nummer)
            except ProcessLookupError:
                break
            ende = self._uhr() + frist
            while self._laeuft_noch() and self._uhr() < ende:
                self._schlafe(0.2)
        self._server = None

    def beende(self) -> None:
        """Nur das hier Gestartete: zuerst der Server, dann die Umgebung."""
        if self._server:
            self._sage("Beende den Server …")
            self._beende_server()
        if not self._eigene_umgebung:
            return
        self._eigene_umgebung = False
        if self._lauscht(self._port):
            self._sage(f"An Port {self._port} läuft inzwischen ein anderer Server: Die Umgebung bleibt.")
            return
        self._sage("Beende die Umgebung …")
        stop = self._lokal("stop", capture_output=True, text=True)
        self._sage((stop.stdout + stop.stderr).strip())
