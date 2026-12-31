"""Angenommene Ereignisse nach Bronze, auch mit noch unbekanntem Ziel."""
from .. import ids, zeit
from ..kontext import Kontext
from .dateien import ereignisdateien


def lauf(k: Kontext) -> None:
    k.tabellen.anhaengen("ereignisse", [
        {
            "ereignis": e["kennung"], "art": e["art"], "geraet": e["geraet"],
            "zeitpunkt": zeit.lesen(e["zeitpunkt"]), "empfangen": zeit.lesen(datei["empfangen"]),
            "daten": ids.kanonisch(e["daten"]),
        }
        for datei in ereignisdateien(k)
        for e in (datei["ereignis"],)
    ])
