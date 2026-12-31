"""Lädt die Java-Pakete aus jars.lock und prüft ihre Prüfsummen."""
import hashlib
import shutil
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from . import versionen

LISTE = Path(__file__).with_name("jars.lock")


class PruefsummenFehler(Exception):
    pass


class DownloadFehler(Exception):
    pass


@dataclass(frozen=True)
class Artefakt:
    sha256: str
    pfad: str

    @property
    def name(self):
        return self.pfad.rsplit("/", 1)[-1]


def liste(gruppe):
    zeilen = (z.split() for z in LISTE.read_text().splitlines() if z and not z.startswith("#"))
    return [Artefakt(sha256, pfad) for g, sha256, pfad in zeilen if g == gruppe]


def ordner(cache, gruppe):
    """Jeder Stand der Liste bekommt einen eigenen Ordner, so mischen sich keine Versionen."""
    stand = hashlib.sha256("".join(a.sha256 for a in liste(gruppe)).encode()).hexdigest()[:10]
    return cache / "jars" / f"{gruppe}-{stand}"


def _pruefsumme(datei):
    with datei.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _holen(url, ziel):
    with urllib.request.urlopen(url, timeout=60) as antwort, ziel.open("wb") as f:
        shutil.copyfileobj(antwort, f)


def _eines(artefakt, ziel_ordner, holen):
    ziel = ziel_ordner / artefakt.name
    if ziel.exists() and _pruefsumme(ziel) == artefakt.sha256:
        return ziel
    teil = ziel.with_name(ziel.name + ".teil")
    try:
        try:
            holen(f"{versionen.MAVEN}/{artefakt.pfad}", teil)
        except OSError as fehler:
            raise DownloadFehler(f"{artefakt.name} ließ sich nicht laden: {fehler}. "
                                 "Netz prüfen und noch einmal starten.") from fehler
        if _pruefsumme(teil) != artefakt.sha256:
            raise PruefsummenFehler(f"Prüfsumme von {artefakt.name} stimmt nicht, Download verworfen")
        teil.replace(ziel)
    finally:
        teil.unlink(missing_ok=True)
    return ziel


def beschaffe(artefakte, ziel_ordner, *, holen=_holen):
    ziel_ordner.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(8) as gleichzeitig:
        return list(gleichzeitig.map(lambda a: _eines(a, ziel_ordner, holen), artefakte))


def fehlen(gruppe, cache):
    ziel = ordner(cache, gruppe)
    return any(not (ziel / a.name).exists() for a in liste(gruppe))
