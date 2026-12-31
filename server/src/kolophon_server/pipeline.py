"""Stößt die Pipeline an: ein Befehl aus der Konfiguration, ohne Shell.

Läufe überlappen nie. Wird während eines Laufs angestoßen, folgt genau ein weiterer je
Sammlung; er sieht alles, was bis dahin in der Ablage liegt.
"""
import os
import signal
import subprocess
import threading
from collections.abc import Mapping, Sequence
from pathlib import Path

from . import protokoll
from .speicher import Sammlung, schema_name


class Pipelinestart:
    def __init__(self, befehl: Sequence[str], wurzel: Path, protokoll: str | None = None, *,
                 umgebung: Mapping[str, str] | None = None, zeitgrenze: float | None = None,
                 ordner: Path | None = None):
        self.befehl = tuple(befehl)
        self.wurzel = Path(wurzel).resolve()
        self.ausgabe = protokoll  # Datei für die Ausgabe des Laufs, sonst verworfen
        self.umgebung = dict(umgebung or {})  # zusätzlich zur eigenen Umgebung
        self.zeitgrenze = zeitgrenze  # Sekunden; danach gilt ein Lauf als hängend
        self.ordner = ordner  # Arbeitsverzeichnis des Befehls, sonst das eigene
        self._offen: dict[str, Sammlung] = {}
        self._faden: threading.Thread | None = None
        self._sperre = threading.Lock()
        self._lauf: subprocess.Popen | None = None
        self._beendet = False

    def anstossen(self, sammlung: Sammlung) -> None:
        if not self.befehl:
            return
        with self._sperre:
            if self._beendet:
                return
            self._offen[sammlung.kennung] = sammlung
            if self._faden is None:
                self._faden = threading.Thread(target=self._arbeite, daemon=True)
                self._faden.start()

    def _arbeite(self) -> None:
        while True:
            with self._sperre:
                if not self._offen:
                    self._faden = None
                    return
                sammlung = self._offen.pop(next(iter(self._offen)))
            self.fuehre_aus(sammlung)

    def warte(self, sekunden: float | None = None) -> bool:
        """True, wenn nichts mehr läuft."""
        faden = self._faden
        if faden is not None:
            faden.join(sekunden)
        return self._faden is None

    def abbrechen(self) -> None:
        """Beim Ende des Servers: wartende Läufe verfallen, ein laufender bekommt Strg+C.

        Von selbst erreicht es ihn in seiner eigenen Prozessgruppe nicht. Was liegen bleibt,
        holt der nächste Start nach.
        """
        with self._sperre:
            self._beendet = True
            self._offen.clear()
            if self._lauf is not None:
                _an_die_gruppe(self._lauf, signal.SIGINT)

    def fuehre_aus(self, sammlung: Sammlung) -> bool:
        """Ein Lauf, auf den gewartet wird. Ein Fehlschlag steht nur im Protokoll."""
        if not self.befehl:
            return True
        werte = {"{sammlung}": sammlung.kennung, "{schema}": schema_name(sammlung.kennung),
                 "{zweck}": sammlung.zweck, "{wurzel}": str(self.wurzel)}
        befehl = []
        for teil in self.befehl:
            for platz, wert in werte.items():
                teil = teil.replace(platz, wert)
            befehl.append(teil)
        try:
            with self._oeffne_ausgabe() as ziel:
                ergebnis = self._starte_und_warte(befehl, ziel)
        except subprocess.TimeoutExpired:
            protokoll.log.error("Pipeline für %s nach %d Sekunden abgebrochen", sammlung.kennung,
                                self.zeitgrenze)
            return False
        except OSError as fehler:
            protokoll.log.error("Pipeline nicht gestartet: %s", protokoll.ort(fehler))
            return False
        if ergebnis:
            protokoll.log.error("Pipeline für %s endete mit %d", sammlung.kennung, ergebnis)
        return ergebnis == 0

    def _starte_und_warte(self, befehl: list[str], ziel) -> int:
        # Eigene Prozessgruppe: `uv run` startet die Pipeline als Unterprozess, der mit enden muss
        with self._sperre:
            lauf = self._lauf = subprocess.Popen(
                befehl, env=os.environ | self.umgebung, stdin=subprocess.DEVNULL, stdout=ziel,
                stderr=ziel, cwd=self.ordner, start_new_session=True)
        with lauf:
            try:
                return lauf.wait(self.zeitgrenze)
            except BaseException:  # auch Zeitgrenze und Strg+C bei `sammlung-anlegen`
                _an_die_gruppe(lauf, signal.SIGKILL)
                raise
            finally:
                self._lauf = None

    def _oeffne_ausgabe(self):
        if not self.ausgabe:
            return open(os.devnull, "ab")
        griff = os.open(self.ausgabe, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        os.fchmod(griff, 0o600)  # auch eine schon vorhandene Datei liest nur der Besitzer
        return os.fdopen(griff, "ab")


def _an_die_gruppe(lauf: subprocess.Popen, zeichen: signal.Signals) -> None:
    if lauf.returncode is None:  # sonst kann die Kennung schon jemand anderem gehören
        try:
            os.killpg(lauf.pid, zeichen)
        except ProcessLookupError:
            pass
