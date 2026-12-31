"""Wie weit ein Bild ist und welche Finde-Antworten gelten.

Eine Antwort gilt, sobald alle ihre Funde gelesen sind; bis dahin die früheren. Was einmal fertig
war, bleibt es: Eine neue Antwort oder ein neuer Prompt nimmt nie ein Buch weg.
"""
from dataclasses import dataclass

from .ki import Ergebnis
from .kontext import Kontext
from .vorbereiten import fund_kennung, lesung


@dataclass(frozen=True)
class Bildstand:
    fertig: bool
    fehler: str | None = None  # Code eines endgültigen Scheiterns
    antworten: tuple[Ergebnis, ...] = ()  # geltende Finde-Antworten, die älteste zuerst


def bildstand(k: Kontext, art: str, bild: str, sha256: str, zeilen: dict[str, dict]) -> Bildstand:
    """`zeilen`: die Funde aus `buchruecken` je Kennung."""
    if bild in k.unlesbar:
        return Bildstand(True, "bild_unlesbar")
    aufgabe = "seite_lesen" if art == "buch" else "buchruecken_finden"
    if art == "buch":
        antworten = ()
        fertig = k.ki.gespeichert(aufgabe, sha256) is not None
    else:
        antworten = tuple(a for a in k.ki.alle(aufgabe, sha256) if _gelesen(k, bild, a, zeilen))
        fertig = bool(antworten)
    if fertig:
        return Bildstand(True, antworten=antworten)
    aufgegeben = k.ki.einmal_aufgegeben(aufgabe, sha256)
    return Bildstand(aufgegeben, "ki_antwort_ungueltig" if aufgegeben else None)


def _gelesen(k: Kontext, bild: str, antwort: Ergebnis, zeilen: dict[str, dict]) -> bool:
    funde = (zeilen.get(fund_kennung(bild, r["rahmen"])) for r in antwort.daten["buchruecken"])
    return all(z is not None and lesung(k, z["sha256"], None).fertig for z in funde)
