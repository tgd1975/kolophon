"""Aus Dateien und Antworten: was mehrere Schritte gleich brauchen."""
from dataclasses import dataclass

from . import bilder, ids
from .konfiguration import Konfiguration
from .kontext import Kontext


def bilddatei(sha: str) -> str:
    return f"bilder/{sha}.jpg"


def fuer_modell(roh: bytes, konfig: Konfiguration) -> bytes:
    """Richtig herum, ohne Metadaten und nicht größer als nötig. Wirft `BildUnlesbar`."""
    bild = bilder.oeffnen(roh, konfig.grenzen.bild_pixel)
    return bilder.jpeg(bilder.verkleinert(bild, konfig.pipeline["bild_kante_hoechstens"]))


def foto_fuer_modell(k: Kontext, datei: str) -> bytes | None:
    """None: unlesbar."""
    try:
        return fuer_modell(k.lies(datei) or b"", k.konfig)
    except bilder.BildUnlesbar:
        return None


def fund_kennung(bild: str, rahmen: dict) -> str:
    """Folgt aus Bild und Rahmen."""
    return ids.kennung("fund", bild, *(float(rahmen[n]) for n in ("x", "y", "breite", "hoehe")))


@dataclass(frozen=True)
class Lesung:
    """Wie weit ein Ausschnitt gelesen ist."""

    fertig: bool
    daten: dict | None = None
    sha: str | None = None  # der gelesene Ausschnitt, auch der gewendete
    zeile: dict | None = None  # aus ki_antworten


def _leer(daten: dict) -> bool:
    return not daten.get("titel") and not daten.get("autor")


def lesung(k: Kontext, sha: str, hole) -> Lesung:
    """Die Lesung eines Ausschnitts. Ergibt sie nichts, wird auch die andere Leserichtung gefragt.

    `hole(sha, bytes)` fragt das Modell oder liefert nur Gespeichertes (None).
    """
    erste = k.ki.gespeichert("ruecken_lesen", sha)
    if erste is None or (hole is not None and k.ki.neu):
        erste = (hole and hole(sha, k.lies(bilddatei(sha)))) or erste
    if erste is None:
        return Lesung(k.ki.aufgegeben("ruecken_lesen", sha), sha=sha)
    if not _leer(erste.daten):
        return Lesung(True, erste.daten, sha, erste.zeile)
    roh = k.lies(bilddatei(sha))
    if roh is None:
        return Lesung(True, erste.daten, sha, erste.zeile)
    gedreht = bilder.gewendet(roh, k.konfig.grenzen.bild_pixel)
    sha_gedreht = ids.sha256(gedreht)
    zweite = k.ki.gespeichert("ruecken_lesen", sha_gedreht)
    if zweite is None and hole is not None:
        k.ablage.speichern(k.sammlung, bilddatei(sha_gedreht), gedreht)
        zweite = hole(sha_gedreht, gedreht)
    if zweite is None:
        return Lesung(k.ki.aufgegeben("ruecken_lesen", sha_gedreht), erste.daten, sha, erste.zeile)
    if not _leer(zweite.daten):
        return Lesung(True, zweite.daten, sha_gedreht, zweite.zeile)
    return Lesung(True, erste.daten, sha, erste.zeile)
