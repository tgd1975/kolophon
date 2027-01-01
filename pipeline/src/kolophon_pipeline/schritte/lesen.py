"""Jeden freigestellten Rücken einzeln lesen."""
from collections import deque

from ..ki import Frage, Offen
from ..kontext import Kontext
from ..vorbereiten import lesung
from .dateien import protokoll


def _naechste_frage(k: Kontext, fund: dict, gefragt: set[tuple[str, str]]) -> Frage | None:
    """Was zu diesem Fund noch zu fragen ist: erst aufrecht, ergibt das nichts, auch gedreht.

    `gefragt`: je Fund, wonach dieser Lauf schon gefragt hat; das fragt er nicht noch einmal.
    """
    offen = []

    def hole(eingabe: str, inhalt: bytes | None):
        if (da := k.ki.erledigt("ruecken_lesen", eingabe)) is not None:
            return da
        if inhalt is not None and not offen and (fund["buchruecken"], eingabe) not in gefragt:
            offen.append(Frage("ruecken_lesen", eingabe, fund["aufnahme"], bild=inhalt))
        return None

    lesung(k, fund["sha256"], hole)
    if not offen:
        return None
    gefragt.add((fund["buchruecken"], offen[0].eingabe))
    return offen[0]


def lauf(k: Kontext) -> None:
    je_bild: dict[str, list[dict]] = {}
    for z in sorted(k.tabellen.lesen("buchruecken"), key=lambda z: (z["gefunden"], z["buchruecken"])):
        je_bild.setdefault(z["bild"], []).append(z)
    # Nach Bildern, früher Abgelehntes hinten
    reihe = deque(sorted(
        (fund for funde in je_bild.values() for fund in funde),
        key=lambda f: k.ki.blieb_ohne_antwort("ruecken_lesen", f["sha256"])))
    gefragt: set[tuple[str, str]] = set()
    zuletzt = None
    for fund, ergebnis in k.ki.der_reihe_nach(reihe, lambda f: _naechste_frage(k, f, gefragt)):
        if fund["bild"] != zuletzt:
            k.ki.spuelen()
            zuletzt = fund["bild"]
        if ergebnis is None:
            continue
        if isinstance(ergebnis, Offen):
            if not ergebnis.endgueltig:
                k.gruende[fund["bild"]] = ergebnis.grund
            protokoll.info("Aufnahme %s, Bild %s: %s", fund["aufnahme"], fund["bild"], ergebnis.grund)
        reihe.appendleft(fund)  # Vielleicht fehlt noch die gedrehte Lesung
    k.ki.spuelen()
