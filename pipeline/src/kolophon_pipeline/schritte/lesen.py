"""Jeden freigestellten Rücken einzeln lesen."""
from itertools import groupby

from ..ki import Offen
from ..kontext import Kontext
from ..vorbereiten import lesung
from .dateien import protokoll


def lauf(k: Kontext) -> None:
    je_bild: dict[str, list[dict]] = {}
    for z in sorted(k.tabellen.lesen("buchruecken"), key=lambda z: (z["gefunden"], z["buchruecken"])):
        je_bild.setdefault(z["bild"], []).append(z)
    # Nach Bildern, früher Abgelehntes hinten
    reihe = sorted(
        (fund for funde in je_bild.values() for fund in funde),
        key=lambda f: k.ki.blieb_ohne_antwort("ruecken_lesen", f["sha256"]))
    for _, funde in groupby(reihe, key=lambda f: f["bild"]):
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
