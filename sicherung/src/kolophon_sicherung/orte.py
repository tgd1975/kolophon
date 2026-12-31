"""Welche Dateien zu einer Sammlung gehören und wo sie liegen."""
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from kolophon_pipeline.ablage import UNVOLLSTAENDIG, schema_name

from .fehler import Abgelehnt

# Erst, was auf Bilder verweist, dann die Bilder: Was neu dazukommt, hat so seine Bilder dabei
_ZUERST = ("eingang", "ereignisse", "abgelegt")


@dataclass(frozen=True)
class Orte:
    bilder: Path  # KOLOPHON_BILDER
    besondere: Path  # eigene Listen für besondere Bücher

    def sammlung(self, sammlung: str) -> Path:
        return self.bilder / schema_name(sammlung)

    @property
    def pilot_wurzel(self) -> Path:
        """Wo pilot/ seine von Hand geprüften Vorlagen führt."""
        return self.bilder.parent / "pilot"

    def pilot(self, sammlung: str) -> Path:
        return self.pilot_wurzel / schema_name(sammlung)


def besondere_datei(bilder: Path, umgebung: Mapping[str, str] | None = None) -> Path:
    """KOLOPHON_BESONDERE, sonst `besondere.toml` im Datenordner neben den Umgebungen."""
    env = os.environ if umgebung is None else umgebung
    if genannt := env.get("KOLOPHON_BESONDERE"):
        return Path(genannt)
    return Path(bilder).resolve().parents[1] / "besondere.toml"


def dateien(ordner: Path) -> list[str]:
    """Alle sichtbaren Dateien, Pfade ab `ordner`. Verstecktes ist halb geschrieben oder eine Sperre."""
    gefunden = []
    for wurzel, unterordner, namen in os.walk(ordner):
        pfade = [Path(wurzel) / n for n in (*unterordner, *namen) if not n.startswith(".")]
        if verknuepft := [p for p in pfade if p.is_symlink()]:
            raise Abgelehnt(f"{verknuepft[0]} ist eine Verknüpfung; die Sicherung nähme ihr Ziel nicht mit.")
        unterordner[:] = [u for u in unterordner if not u.startswith(".")]
        gefunden += [(Path(wurzel) / n).relative_to(ordner).as_posix()
                     for n in namen if not n.startswith(".")]

    def rang(name: str):
        erster = name.split("/")[0]
        return (_ZUERST.index(erster) if erster in _ZUERST else len(_ZUERST), name)

    return sorted(gefunden, key=rang)


def belegt(orte: Orte) -> list[str]:
    """Ordner, in denen schon etwas liegt, auch von einer abgebrochenen Wiederherstellung."""
    ergebnis = []
    for wurzel in (orte.bilder, orte.pilot_wurzel):
        for ordner, _, namen in os.walk(wurzel):
            if any(not n.startswith(".") or n == UNVOLLSTAENDIG for n in namen):
                ergebnis.append(ordner)
                break
    return ergebnis
