"""Erst nach Gold: Welche Ereignisse und Nachfotos in den Verkaufstabellen wirken (contracts/)."""
from ..kontext import Kontext


def lauf(k: Kontext, beruecksichtigt: set[str]) -> None:
    k.tabellen.anhaengen("verarbeitet", [{"ereignis": e} for e in sorted(beruecksichtigt)])
