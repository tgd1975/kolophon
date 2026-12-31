"""Das Modell wählt die Ausgabe, nur aus der Liste des Katalogs."""
from .. import bestand
from ..ki import Offen
from ..kontext import Kontext


def lauf(k: Kontext) -> None:
    def waehle(exemplar, eingabe: str, text: str, anzahl: int):
        ergebnis = k.ki.frage(
            "ausgabe_waehlen", eingabe, exemplar.aufnahme, text=text,
            pruefung=lambda d: d["index"] is None or d["index"] < anzahl)
        return None if isinstance(ergebnis, Offen) else ergebnis

    try:
        bestand.zusammensetzen(k, waehle=waehle)
    finally:
        k.ki.spuelen()
