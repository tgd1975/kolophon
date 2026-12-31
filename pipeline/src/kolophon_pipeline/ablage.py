"""Anschluss an den Bildspeicher: Dateien zwischen Server und Pipeline (contracts/, Entscheidung 0015).

Lokal ein Ordner, in Databricks ein Volume. Beides ist ein Pfad; in `eingang/` und `ereignisse/`
wird nichts geändert, nur Unbrauchbares wandert nach `abgelegt/`.
"""
import fcntl
import json
import os
import re
import uuid
from contextlib import contextmanager
from pathlib import Path

from . import ids

_SAMMLUNG = re.compile(r"[a-z][a-z0-9-]{0,39}")
# Marke einer angefangenen Wiederherstellung (sicherung/): Solange sie liegt, läuft nichts.
UNVOLLSTAENDIG = ".wiederherstellung-laeuft"


class Unvollstaendig(Exception):
    """Die Sammlung ist nur zum Teil wiederhergestellt."""


def schema_name(sammlung: str) -> str:
    """Ordner und Schema im Katalog heißen gleich, mit _ statt -."""
    if not _SAMMLUNG.fullmatch(sammlung):
        raise ValueError("keine gültige Sammlungskennung")
    return sammlung.replace("-", "_")


class OrdnerAblage:
    def __init__(self, wurzel: Path):
        self.wurzel = Path(wurzel)

    def ordner(self, sammlung: str) -> Path:
        return self.wurzel / schema_name(sammlung)

    def anlegen(self, sammlung: str) -> None:
        for teil in ("bilder/klein", "bilder/gross", "eingang", "ereignisse", "abgelegt"):
            (self.ordner(sammlung) / teil).mkdir(parents=True, exist_ok=True)

    def dateien(self, sammlung: str, teil: str) -> list[str]:
        """Namen der JSON-Dateien; Sichtbares ist vollständig, Verstecktes wird noch geschrieben."""
        ordner = self.ordner(sammlung) / teil
        if not ordner.is_dir():
            return []
        return sorted(p.name for p in ordner.glob("*.json") if p.is_file() and not p.name.startswith("."))

    def lesen(self, sammlung: str, datei: str) -> bytes | None:
        try:
            return (self.ordner(sammlung) / datei).read_bytes()
        except FileNotFoundError:
            return None

    def vorhanden(self, sammlung: str, datei: str) -> bool:
        return (self.ordner(sammlung) / datei).is_file()

    def speichern(self, sammlung: str, datei: str, inhalt: bytes, *, ueberschreiben: bool = False) -> None:
        """Erst fertig schreiben, dann umbenennen. Vorhandenes bleibt, außer beim Stand."""
        ziel = self.ordner(sammlung) / datei
        if ziel.exists() and not ueberschreiben:
            return
        ziel.parent.mkdir(parents=True, exist_ok=True)
        halb = ziel.with_name(f".{ziel.name}.{uuid.uuid4().hex}.tmp")
        halb.write_bytes(inhalt)
        os.replace(halb, ziel)

    def ablegen(self, sammlung: str, teil: str, name: str) -> None:
        quelle = self.ordner(sammlung) / teil / name
        ziel = self.ordner(sammlung) / "abgelegt" / name
        ziel.parent.mkdir(parents=True, exist_ok=True)
        if ziel.exists() and quelle.exists() and ziel.read_bytes() != quelle.read_bytes():
            ziel = ziel.with_name(f"{ids.sha256(quelle.read_bytes())[:8]}-{name}")
        os.replace(quelle, ziel)

    def stand_lesen(self, sammlung: str) -> dict | None:
        inhalt = self.lesen(sammlung, "stand.json")
        return None if inhalt is None else json.loads(inhalt)

    def stand_schreiben(self, sammlung: str, stand: dict) -> None:
        self.speichern(sammlung, "stand.json", ids.kanonisch(stand).encode(), ueberschreiben=True)

    @contextmanager
    def lauf_sperre(self, sammlung: str):
        """Nur ein Lauf je Sammlung auf diesem Rechner; der zweite wartet.

        Die Sperre hält der Prozess, der arbeitet: Sie bleibt auch, wenn sein Aufrufer abbricht.
        """
        ordner = self.ordner(sammlung)
        ordner.mkdir(parents=True, exist_ok=True)
        # Im Ordner der Sammlung: Ein Name unter /tmp wäre zu erraten und vorab zu belegen
        with open(ordner / ".lauf.lock", "a") as datei:
            fcntl.flock(datei, fcntl.LOCK_EX)
            if (ordner / UNVOLLSTAENDIG).exists():
                raise Unvollstaendig(sammlung)
            yield
