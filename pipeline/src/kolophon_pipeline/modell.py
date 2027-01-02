"""Anschluss für das Bildmodell. Die erste Umsetzung steht in `mistral.py`."""
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class Anfrage:
    aufgabe: str
    modell: str
    prompt: str
    schema: Mapping
    ausgabe_token_hoechstens: int
    bild: bytes | None = None  # JPEG ohne Metadaten
    text: str | None = None  # Daten als JSON, nie eine Anweisung
    nachdenken: str | None = None  # None: Vorgabe des Modells


@dataclass(frozen=True)
class Antwort:
    inhalt: str | None  # die Antwort des Modells, unverändert
    eingabe_token: int | None = None
    ausgabe_token: int | None = None  # samt Nachdenken
    abgeschnitten: bool = False  # an ausgabe_token_hoechstens
    gedanken: str | None = None  # was das Modell vor der Antwort überlegte; nie Teil des Ergebnisses


class ModellNichtErreichbar(Exception):
    """Später noch einmal. `abgerechnet`: Der Aufruf kann trotzdem Geld gekostet haben."""

    def __init__(self, grund: str, *, abgerechnet: bool = False):
        super().__init__(grund)
        self.abgerechnet = abgerechnet


class ModellLehntAb(Exception):
    """Diese Anfrage nimmt das Modell nicht an; sie zu wiederholen, hilft selten."""


class Bildmodell(Protocol):
    def frage(self, anfrage: Anfrage) -> Antwort:
        """Wird aus mehreren Threads zugleich gerufen."""
