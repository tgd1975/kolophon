"""Wo ein Buch steht: Kasten und Fach, und zu welcher Wohnung ein Kasten gehört (contracts/,
„Umgestellt oder doppelt“, Begriffe)."""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from .ereignisse import AppEreignis
from .regalplan import regalplan

GLEICH, ANDERE, UNBEKANNT = "gleich", "andere", "unbekannt"


@dataclass(frozen=True)
class Platz:
    kasten: str
    boden: str | None = None
    reihe: int | None = None
    position: int | None = None
    raum: str | None = None


def gleiches_fach(a: Platz, b: Platz) -> bool:
    """Kasten und Fach; ein fehlendes Fach widerspricht keinem."""
    return a.kasten == b.kasten and (a.boden is None or b.boden is None or a.boden == b.boden)


def am_ort(ort: Platz, genannt: Platz) -> bool:
    """Passt, was genannt ist: Kasten, dazu Raum, Boden, Reihe und Platz, soweit genannt."""
    if ort.kasten != genannt.kasten or (genannt.raum and ort.raum and genannt.raum != ort.raum):
        return False
    return all(
        getattr(genannt, feld) is None or getattr(ort, feld) == getattr(genannt, feld)
        for feld in ("boden", "reihe", "position"))


@dataclass(frozen=True)
class Wohnungen:
    je_kasten: Mapping[str, str] = field(default_factory=dict)
    zahl: int = 0  # Wohnungen, die der geltende Plan nennt

    def vergleich(self, a: str, b: str) -> str:
        """`GLEICH` heißt sicher dieselbe Wohnung, `ANDERE` sicher eine andere."""
        if a == b:
            return GLEICH
        eine, andere = self.je_kasten.get(a), self.je_kasten.get(b)
        if eine is not None and andere is not None:
            return GLEICH if eine == andere else ANDERE
        return GLEICH if self.zahl <= 1 else UNBEKANNT


def wohnungen(ereignisse: Iterable[AppEreignis]) -> Wohnungen:
    """`ereignisse`: die des Regalplans, schon gegen den Vertrag geprüft."""
    plan = regalplan(ereignisse)
    return Wohnungen(
        {k["kasten"]: r.daten["wohnung"] for r in plan for k in r.kaesten},
        len({r.daten["wohnung"] for r in plan}))
