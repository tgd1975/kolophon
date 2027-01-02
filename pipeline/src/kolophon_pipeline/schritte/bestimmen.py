"""Kataloge fragen und das Modell die Ausgabe wählen lassen, nur aus den Treffern.

Dabei wird der Bestand des Laufs zusammengesetzt; die folgenden Schritte nehmen ihn.
"""
from collections import deque
from dataclasses import dataclass, field

from .. import bestand
from ..auswerten import ausgabe_bestimmen
from ..exemplar import Exemplar
from ..ki import Frage, Offen
from ..kontext import Kontext
from ..rueckenvergleich import Vergleiche

AUFGABE = "ausgabe_waehlen"


def _frage(exemplar: Exemplar, eingabe: str, text: str, anzahl: int) -> Frage:
    return Frage(AUFGABE, eingabe, exemplar.aufnahme, text=text,
                 pruefung=lambda d: d["index"] is None or d["index"] < anzahl,
                 exemplar=exemplar.kennung)


@dataclass
class _Fall:
    """Ein Exemplar, dessen Ausgabe zu bestimmen ist."""

    exemplar: Exemplar
    isbn: str | None
    # Was die Kataloge dazu sagten, auch None: Nach der Wahl wird kein Katalog noch einmal gefragt
    treffer: dict = field(default_factory=dict)


def _alle_bestimmen(k: Kontext, exemplare: list[tuple[Exemplar, str | None]]) -> None:
    """Wie `ausgabe_bestimmen` je Exemplar, nur dass die Fragen an das Modell nebenher laufen."""

    def bestimme(fall: _Fall, waehle) -> None:
        def hole(quelle, suche):
            if (quelle, suche) not in fall.treffer:
                fall.treffer[quelle, suche] = k.kataloge.frage(quelle, suche)
            return fall.treffer[quelle, suche]

        ausgabe_bestimmen(k, fall.exemplar, fall.isbn, hole, waehle)

    def frage_zu(fall: _Fall) -> Frage | None:
        offen = []

        def waehle(exemplar, eingabe: str, text: str, anzahl: int):
            da = k.ki.erledigt(AUFGABE, eingabe)
            if da is None:
                offen.append(_frage(exemplar, eingabe, text, anzahl))
            return da

        bestimme(fall, waehle)
        return offen[0] if offen else None

    reihe = deque(_Fall(e, isbn) for e, isbn in exemplare)
    for fall, ergebnis in k.ki.der_reihe_nach(reihe, frage_zu):
        if ergebnis is not None:
            bestimme(fall, lambda e, eingabe, text, anzahl: _gilt(k, eingabe, ergebnis))


def _gilt(k: Kontext, eingabe: str, ergebnis):
    """Geht gerade keine neue Wahl, bleibt es bei der früheren."""
    return k.ki.gespeichert(AUFGABE, eingabe) if isinstance(ergebnis, Offen) else ergebnis


def lauf(k: Kontext) -> None:
    def waehle(exemplar, eingabe: str, text: str, anzahl: int):
        f = _frage(exemplar, eingabe, text, anzahl)
        ergebnis = k.ki.frage(f.aufgabe, f.eingabe, f.aufnahme, text=f.text, pruefung=f.pruefung)
        return _gilt(k, eingabe, ergebnis)

    try:
        k.bestand = bestand.zusammensetzen(
            k, hole=k.kataloge.frage, waehle=waehle, alle_bestimmen=_alle_bestimmen,
            vergleiche=Vergleiche(k, fragen=True))
    finally:
        k.kataloge.spuelen()
        k.ki.spuelen()
