"""Welche Kästen zu welchem Regal gehören (contracts/, „Regalplan“, Entscheidung 0018).

Der Plan ändert an keinem Buch etwas. `daten` ist das der Ereignisse `regal_beschrieben` und
`regal_entfernt`, schon gegen den Vertrag geprüft.
"""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .ereignisse import AppEreignis, Ereignisart

REGAL_ARTEN = (Ereignisart.REGAL_BESCHRIEBEN, Ereignisart.REGAL_ENTFERNT)
OBENAUF = "OBEN"
_RAND = 1e-9  # 0.7 + 0.3 ist als Gleitkommazahl nicht genau 1


@dataclass(frozen=True)
class Regal:
    ereignis: AppEreignis  # die geltende Beschreibung
    daten: Mapping
    kaesten: tuple[Mapping, ...]  # ohne die, die ein jüngeres Regal beansprucht


def _rang(e: AppEreignis) -> tuple:
    return e.zeitpunkt, e.kennung


def regalplan(ereignisse: Iterable[AppEreignis]) -> list[Regal]:
    """Je Regal gilt das jüngste Ereignis; ein Kasten steht nur im jüngsten Regal, das ihn nennt."""
    je: dict[str, AppEreignis] = {}
    for e in ereignisse:
        if e.art not in REGAL_ARTEN:
            continue
        kennung = e.daten["regal"]
        if kennung not in je or _rang(e) > _rang(je[kennung]):
            je[kennung] = e
    vergeben: set[str] = set()
    plan = []
    for e in sorted(je.values(), key=_rang, reverse=True):
        if e.art != Ereignisart.REGAL_BESCHRIEBEN:
            continue
        kaesten = tuple(k for k in e.daten["kaesten"] if k["kasten"] not in vergeben)
        vergeben.update(k["kasten"] for k in kaesten)
        plan.append(Regal(e, e.daten, kaesten))
    return sorted(plan, key=lambda r: tuple(r.daten[n] for n in ("wohnung", "zimmer", "name", "regal")))


def _doppelt(werte: list) -> bool:
    return len(set(werte)) < len(werte)


def _im_foto(teil: Mapping) -> bool:
    umriss = teil.get("umriss")
    return umriss is None or (umriss["x"] + umriss["breite"] <= 1 + _RAND
                              and umriss["y"] + umriss["hoehe"] <= 1 + _RAND)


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
        if not all(map(_im_foto, (kasten, *kasten["faecher"]))):
            return False
    return True


def kasten_vergeben(neu: AppEreignis, angenommene: Iterable[AppEreignis]) -> bool:
    """Ob `neu` gelten würde und einen Kasten nennt, der gerade in einem anderen Regal steht."""
    if neu.art != Ereignisart.REGAL_BESCHRIEBEN:
        return False
    regal = neu.daten["regal"]
    angenommene = [e for e in angenommene if e.art in REGAL_ARTEN]
    if any(e.daten["regal"] == regal and _rang(e) > _rang(neu) for e in angenommene):
        return False  # schon überholt, es ändert nichts
    genannt = {k["kasten"] for k in neu.daten["kaesten"]}
    return any(k["kasten"] in genannt
               for r in regalplan(angenommene) if r.daten["regal"] != regal for k in r.kaesten)


def ablehnungsgrund(neu: AppEreignis, angenommene: Iterable[AppEreignis]) -> str | None:
    """None heißt annehmen. `neu` ist eines der `REGAL_ARTEN`."""
    if neu.art == Ereignisart.REGAL_BESCHRIEBEN and not stimmig(neu.daten):
        return "plan_widerspruechlich"
    return "kasten_vergeben" if kasten_vergeben(neu, angenommene) else None
