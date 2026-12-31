"""Die Kataloge fragen, für jedes Exemplar, das Titel oder ISBN hat."""
from .. import bestand
from ..kontext import Kontext


def lauf(k: Kontext) -> None:
    try:
        bestand.zusammensetzen(k, hole=k.kataloge.frage)
    finally:
        k.kataloge.spuelen()
