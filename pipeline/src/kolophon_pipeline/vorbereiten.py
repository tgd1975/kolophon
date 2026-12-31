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

    `hole(eingabe, bytes)` fragt das Modell oder liefert nur Gespeichertes (None). Die Eingabe
    der gedrehten Lesung folgt aus dem Ausschnitt, nicht aus dem gerechneten Bild (contracts/).
    """
    erste = k.ki.gespeichert("ruecken_lesen", sha)
    if erste is None or (hole is not None and k.ki.neu):
        erste = (hole and hole(sha, k.lies(bilddatei(sha)))) or erste
    if erste is None:
        return Lesung(k.ki.einmal_aufgegeben("ruecken_lesen", sha), sha=sha)
    aufrecht = Lesung(True, erste.daten, sha, erste.zeile)
    if not _leer(erste.daten):
        return aufrecht
    eingabe = ids.sha256(sha + "gewendet")
    zweite = k.ki.gespeichert("ruecken_lesen", eingabe)
    if hole is not None and (zweite is None or k.ki.neu):
        if (bild := _gedreht(k, sha)) is None:
            return aufrecht
        zweite = hole(eingabe, bild) or zweite
    if zweite is None:
        # Die gedrehte Lesung fehlt noch: Bis dahin gilt, was früher zu lesen war
        if frueher := [a for a in k.ki.alle("ruecken_lesen", sha) if not _leer(a.daten)]:
            return Lesung(True, frueher[-1].daten, sha, frueher[-1].zeile)
        fertig = k.ki.einmal_aufgegeben("ruecken_lesen", eingabe)
        return Lesung(fertig, erste.daten, sha, erste.zeile)
    if _leer(zweite.daten) or (bild := _gedreht(k, sha)) is None:
        return aufrecht
    # Die Regalansicht zeigt den Rücken so, wie er sich lesen ließ
    sha_bild = ids.sha256(bild)
    k.ablage.speichern(k.sammlung, bilddatei(sha_bild), bild)
    return Lesung(True, zweite.daten, sha_bild, zweite.zeile)


def _gedreht(k: Kontext, sha: str) -> bytes | None:
    if sha not in k.gedreht:
        roh = k.lies(bilddatei(sha))
        k.gedreht[sha] = None if roh is None else bilder.gewendet(roh, k.konfig.grenzen.bild_pixel)
    return k.gedreht[sha]
