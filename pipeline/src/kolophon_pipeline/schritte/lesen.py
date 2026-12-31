"""Jeden freigestellten Rücken einzeln lesen."""
from ..ki import Offen
from ..kontext import Kontext
from ..vorbereiten import lesung
from .dateien import protokoll


def lauf(k: Kontext) -> None:
    je_bild: dict[str, list[dict]] = {}
    for z in sorted(k.tabellen.lesen("buchruecken"), key=lambda z: (z["gefunden"], z["buchruecken"])):
        je_bild.setdefault(z["bild"], []).append(z)
    for bild, funde in je_bild.items():
        for fund in funde:

            def fragen(sha: str, inhalt: bytes | None, fund=fund):
                if inhalt is None:
                    return None
                ergebnis = k.ki.frage("ruecken_lesen", sha, fund["aufnahme"], bild=inhalt)
                if isinstance(ergebnis, Offen):
                    if not ergebnis.endgueltig:
                        k.gruende[fund["bild"]] = ergebnis.grund
                    protokoll.info("Aufnahme %s, Bild %s: %s", fund["aufnahme"], fund["bild"],
                                   ergebnis.grund)
                    return None
                return ergebnis

            lesung(k, fund["sha256"], fragen)
        k.ki.spuelen()
