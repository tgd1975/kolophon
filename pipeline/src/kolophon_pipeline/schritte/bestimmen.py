"""Kataloge fragen und das Modell die Ausgabe wählen lassen, nur aus den Treffern.

Dabei wird der Bestand des Laufs zusammengesetzt; die folgenden Schritte nehmen ihn.
"""
from .. import bestand
from ..ki import Offen
from ..kontext import Kontext


def lauf(k: Kontext) -> None:
    def waehle(exemplar, eingabe: str, text: str, anzahl: int):
        ergebnis = k.ki.frage(
            "ausgabe_waehlen", eingabe, exemplar.aufnahme, text=text,
            pruefung=lambda d: d["index"] is None or d["index"] < anzahl)
        # Geht gerade keine neue Wahl, bleibt es bei der früheren
        return k.ki.gespeichert("ausgabe_waehlen", eingabe) if isinstance(ergebnis, Offen) else ergebnis

    try:
        k.bestand = bestand.zusammensetzen(k, hole=k.kataloge.frage, waehle=waehle)
    finally:
        k.kataloge.spuelen()
        k.ki.spuelen()
