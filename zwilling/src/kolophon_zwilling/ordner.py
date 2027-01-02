"""Wohin geschrieben wird: nur in eigene Ordner, nur für den Besitzer lesbar, nie dorthin, wo Git es sieht."""
import glob
import os
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from kolophon_lokal.voraussetzungen import pruefe_ausgeschlossen

# Liegt in jedem Ordner, den das Werkzeug geschrieben hat. Ohne sie wird kein vorhandener ersetzt
MARKE = ".kolophon-zwilling"
_ANDERES = "Im Zielordner liegt schon anderes. Einen leeren oder neuen Ordner nehmen."


class Abgelehnt(Exception):
    """Eine Meldung für den Menschen, ohne Inhalte aus dem Bestand."""


def _eigen(ordner: Path, inhalt: str) -> bool:
    marke = ordner / MARKE
    return not any(ordner.iterdir()) or marke.is_file() and marke.read_text(encoding="utf-8") == inhalt


def pruefe(ziel: Path, bilder: Path, inhalt: str) -> Path:
    """`inhalt`: was hineinkommt, etwa Befehl und Sammlung. Gibt das Ziel ohne `..` und ohne Verweise."""
    ziel = ziel.absolute()
    if ziel.name in ("", "..") or ziel.is_symlink() or (ziel.exists() and not ziel.is_dir()):
        raise Abgelehnt("Das Ziel ist kein Ordner.")
    ziel, bilder = ziel.parent.resolve() / ziel.name, bilder.resolve()
    if ziel == bilder or ziel in bilder.parents or bilder in ziel.parents:
        raise Abgelehnt("Der Zielordner darf nicht im Ordner der Bilder liegen oder ihn enthalten.")
    if meldung := pruefe_ausgeschlossen(ziel):
        raise Abgelehnt(meldung)
    if ziel.is_dir() and not _eigen(ziel, inhalt):
        raise Abgelehnt(_ANDERES)
    return ziel


def reste(ziel: Path) -> list[Path]:
    """Was ein hart abgebrochener Aufruf liegen ließ, oder woran gerade ein anderer schreibt."""
    aehnlich = ziel.parent.glob(f".{glob.escape(ziel.name)}.*") if ziel.parent.is_dir() else ()
    return sorted(p for p in aehnlich if p.is_dir() and not p.is_symlink() and (p / MARKE).is_file())


def schreibe(datei: Path, inhalt: str | bytes) -> None:
    daten = inhalt.encode("utf-8", "replace") if isinstance(inhalt, str) else inhalt
    with os.fdopen(os.open(datei, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as offen:
        offen.write(daten)


def ersetze(ziel: Path, inhalt: str, fuelle: Callable[[Path], None]) -> None:
    """Erst ganz fertig schreiben, dann tauschen: Nach einem Fehler steht das Alte noch da."""
    ziel.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # mkdtemp legt den Ordner mit 0700 an
    neu = Path(tempfile.mkdtemp(prefix=f".{ziel.name}.", dir=ziel.parent))
    try:
        # Zuerst: Der Zwischenordner heißt anders als das Ziel, eine Regel in .gitignore trifft ihn nicht
        schreibe(neu / ".gitignore", "*\n")
        schreibe(neu / MARKE, inhalt)
        fuelle(neu)
        if not ziel.exists():
            os.replace(neu, ziel)
            return
        alt = Path(tempfile.mkdtemp(prefix=f".{ziel.name}.alt.", dir=ziel.parent))
        os.replace(ziel, alt)
        try:
            # Noch einmal: Seit der Prüfung kann jemand etwas hineingelegt haben
            if not _eigen(alt, inhalt):
                raise Abgelehnt(_ANDERES)
            os.replace(neu, ziel)
        except BaseException:
            os.replace(alt, ziel)
            raise
        shutil.rmtree(alt)
    finally:
        shutil.rmtree(neu, ignore_errors=True)
