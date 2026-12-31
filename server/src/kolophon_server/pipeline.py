"""Stößt die Pipeline an: ein Befehl aus der Konfiguration, ohne Shell.

Läufe überlappen nie. Wird während eines Laufs angestoßen, folgt genau ein weiterer je
Sammlung; er sieht alles, was bis dahin in der Ablage liegt.
"""
import os
import subprocess
import threading
from collections.abc import Sequence
from pathlib import Path

from . import protokoll
from .speicher import Sammlung


class Pipelinestart:
    def __init__(self, befehl: Sequence[str], wurzel: Path, protokoll: str | None = None):
        self.befehl = tuple(befehl)
        self.wurzel = Path(wurzel).resolve()
        self.ausgabe = protokoll  # Datei für die Ausgabe des Laufs, sonst verworfen
        self._offen: dict[str, Sammlung] = {}
        self._faden: threading.Thread | None = None
        self._sperre = threading.Lock()

    def anstossen(self, sammlung: Sammlung) -> None:
        if not self.befehl:
            return
        with self._sperre:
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

    def fuehre_aus(self, sammlung: Sammlung) -> bool:
        """Ein Lauf, auf den gewartet wird. Ein Fehlschlag steht nur im Protokoll."""
        if not self.befehl:
            return True
        werte = {"{sammlung}": sammlung.kennung, "{schema}": sammlung.kennung.replace("-", "_"),
                 "{zweck}": sammlung.zweck, "{wurzel}": str(self.wurzel)}
        befehl = []
        for teil in self.befehl:
            for platz, wert in werte.items():
                teil = teil.replace(platz, wert)
            befehl.append(teil)
        umgebung = os.environ | {"KOLOPHON_SAMMLUNG": sammlung.kennung,
                                 "KOLOPHON_ZWECK": sammlung.zweck}
        try:
            with open(self.ausgabe or os.devnull, "ab") as ziel:
                ergebnis = subprocess.run(
                    befehl, env=umgebung, stdin=subprocess.DEVNULL, stdout=ziel, stderr=ziel)
        except OSError as fehler:
            protokoll.log.error("Pipeline nicht gestartet: %s", protokoll.ort(fehler))
            return False
        if ergebnis.returncode:
            protokoll.log.error("Pipeline für %s endete mit %d", sammlung.kennung,
                                ergebnis.returncode)
        return ergebnis.returncode == 0
