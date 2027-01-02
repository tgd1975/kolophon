"""Welche Kästen zu welchem Regal gehören (contracts/, „Regalplan“, Entscheidung 0018).

Der Plan ändert an keinem Buch etwas. `daten` ist das der Ereignisse `regal_beschrieben` und
`regal_entfernt`, schon gegen den Vertrag geprüft.
"""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .ereignisse import REGAL_ARTEN, AppEreignis, Ereignisart

OBENAUF = "OBEN"


@dataclass(frozen=True)
class Regal:
    ereignis: AppEreignis  # die geltende Beschreibung
    daten: Mapping
    kaesten: tuple[Mapping, ...]  # ohne die, die ein jüngeres Regal beansprucht


def _rang(e: AppEreignis) -> tuple:
    return e.zeitpunkt, e.kennung


def regalplan(ereignisse: Iterable[AppEreignis]) -> list[Regal]:
    """Je Regal gilt das jüngste Ereignis; ein Kasten steht nur im Regal mit der jüngsten geltenden
    Beschreibung, die ihn nennt. Gibt sie ihn frei, hat ihn wieder die nächstjüngere."""
    je: dict[str, AppEreignis] = {}
    for e in ereignisse:
        if e.art not in REGAL_ARTEN:
            continue
        kennung = e.daten["regal"]
        if kennung not in je or _rang(e) > _rang(je[kennung]):
            je[kennung] = e
    belegt: set[str] = set()
    plan = []
    for e in sorted(je.values(), key=_rang, reverse=True):
        if e.art != Ereignisart.REGAL_BESCHRIEBEN:
            continue
        kaesten = tuple(k for k in e.daten["kaesten"] if k["kasten"] not in belegt)
        belegt.update(k["kasten"] for k in kaesten)
        plan.append(Regal(e, e.daten, kaesten))
    return sorted(plan, key=lambda r: tuple(r.daten[n] for n in ("wohnung", "zimmer", "name", "regal")))


def _doppelt(werte: list) -> bool:
    return len(set(werte)) < len(werte)


def stimmig(daten: Mapping) -> bool:
    """Ob sich die Beschreibung eines Regals nicht selbst widerspricht."""
    kaesten = daten["kaesten"]
    if any(_doppelt(werte) for werte in (
            [k["kasten"] for k in kaesten], [k["buchstabe"] for k in kaesten],
            [(k["spalte"], k["ebene"]) for k in kaesten])):
        return False
    for kasten in kaesten:
        boeden = [f["boden"] for f in kasten["faecher"]]
        if _doppelt(boeden) or OBENAUF in boeden[1:]:
            return False
    return True


def vergebene_kennungen(ereignisse: Iterable[AppEreignis]) -> dict[str, tuple[str, ...]]:
    """Jede je beschriebene Kastenkennung mit allen je genannten Böden, beides sortiert. Auch aus
    überholten Beschreibungen und entfernten Regalen: Bücher stehen vielleicht noch dort."""
    je: dict[str, set[str]] = {}
    for e in ereignisse:
        if e.art == Ereignisart.REGAL_BESCHRIEBEN:
            for kasten in e.daten["kaesten"]:
                je.setdefault(kasten["kasten"], set()).update(f["boden"] for f in kasten["faecher"])
    return {kasten: tuple(sorted(je[kasten])) for kasten in sorted(je)}
