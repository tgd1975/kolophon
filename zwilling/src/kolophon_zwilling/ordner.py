"""Wohin geschrieben wird: nur in eigene Ordner, nur für den Besitzer lesbar, nie dorthin, wo Git es sieht."""
import os
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from kolophon_lokal.voraussetzungen import pruefe_ausgeschlossen

# Liegt in jedem Ordner, den das Werkzeug geschrieben hat. Ohne sie wird kein vorhandener ersetzt
MARKE = ".kolophon-zwilling"


class Abgelehnt(Exception):
    """Eine Meldung für den Menschen, ohne Inhalte aus dem Bestand."""


def pruefe(ziel: Path, bilder: Path) -> None:
    if meldung := pruefe_ausgeschlossen(ziel):
        raise Abgelehnt(meldung)
    if ziel == bilder or ziel in bilder.parents or bilder in ziel.parents:
        raise Abgelehnt("Der Zielordner darf nicht im Ordner der Bilder liegen oder ihn enthalten.")
    if ziel.is_symlink() or (ziel.exists() and not ziel.is_dir()):
        raise Abgelehnt("Das Ziel ist kein Ordner.")
    if ziel.is_dir() and any(ziel.iterdir()) and not (ziel / MARKE).is_file():
        raise Abgelehnt("Im Zielordner liegt schon anderes. Einen leeren oder neuen Ordner nehmen.")


def schreibe(datei: Path, inhalt: str | bytes) -> None:
    daten = inhalt.encode("utf-8", "replace") if isinstance(inhalt, str) else inhalt
    with os.fdopen(os.open(datei, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as offen:
        offen.write(daten)


def ersetze(ziel: Path, fuelle: Callable[[Path], None]) -> None:
    """Erst ganz fertig schreiben, dann tauschen: Nach einem Abbruch steht das Alte noch da."""
    ziel.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # mkdtemp legt den Ordner mit 0700 an
    neu = Path(tempfile.mkdtemp(prefix=f".{ziel.name}.", dir=ziel.parent))
    try:
        schreibe(neu / MARKE, "")
        fuelle(neu)
        if ziel.exists():
            alt = Path(tempfile.mkdtemp(prefix=f".{ziel.name}.alt.", dir=ziel.parent))
            os.replace(ziel, alt)
            os.replace(neu, ziel)
            shutil.rmtree(alt)
        else:
            os.replace(neu, ziel)
    finally:
        shutil.rmtree(neu, ignore_errors=True)
