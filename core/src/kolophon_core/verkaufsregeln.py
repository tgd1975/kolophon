"""Regelleser für config/verkaufsregeln.toml. Er bekommt das eingelesene Wörterbuch."""
from collections.abc import Mapping
from dataclasses import dataclass, fields

from .schwellen import Schwellen
from .status import Status

BEDINGUNGEN = frozenset({"isbn", "fremdsprachig", "gattung", "merkmal", "jahr_vor", "jahr_ab"})
GATTUNGEN = ("belletristik", "sachbuch", "fachbuch", "kunstband", "lexikon", "sonstiges")
HOECHSTE_BLOCKGROESSE = 100  # mehr nimmt kein Ankäufer in einem Zug
WEGE = frozenset({Status.VERKAUFEN, Status.ANTIQUARIAT, Status.SPENDEN})


@dataclass(frozen=True)
class Regel:
    name: str
    weg: Status
    hinweis: str
    begruendung: str
    wenn: tuple[tuple[tuple[str, object], ...], ...]  # Alternativen aus Bedingungen


@dataclass(frozen=True)
class Verkaufsregeln:
    hauptsprache: str
    blockgroesse: int
    merkmale: Mapping[str, str]  # Bezeichnungen für die Begründung
    regeln: tuple[Regel, ...]


def verkaufsregeln_lesen(daten: Mapping) -> Verkaufsregeln:
    blockgroesse = daten["isbn_liste"]["blockgroesse"]
    if not 1 <= blockgroesse <= HOECHSTE_BLOCKGROESSE:
        raise ValueError(f"blockgroesse muss zwischen 1 und {HOECHSTE_BLOCKGROESSE} liegen")
    merkmale = dict(daten["merkmale"])
    schwellen = {f.name for f in fields(Schwellen)}
    erlaubt = {"merkmal": set(merkmale), "gattung": set(GATTUNGEN),
               "jahr_vor": schwellen, "jahr_ab": schwellen}
    return Verkaufsregeln(
        hauptsprache=daten["hauptsprache"],
        blockgroesse=blockgroesse,
        merkmale=merkmale,
        regeln=tuple(_regel(eintrag, erlaubt) for eintrag in daten["regel"]),
    )


def _regel(eintrag: Mapping, erlaubt: Mapping[str, set[str]]) -> Regel:
    name = eintrag["name"]
    if eintrag["weg"] not in WEGE:
        raise ValueError(f"Regel {name}: unbekannter Weg {eintrag['weg']}")
    alternativen = eintrag["wenn"]
    if not alternativen or not all(alternativen):
        raise ValueError(f"Regel {name}: ohne Bedingung")
    for bedingungen in alternativen:
        if unbekannt := set(bedingungen) - BEDINGUNGEN:
            raise ValueError(f"Regel {name}: unbekannte Bedingung {sorted(unbekannt)}")
        for bedingung, namen in erlaubt.items():
            wert = bedingungen.get(bedingung, [])
            werte = set(wert if isinstance(wert, list) else [wert])
            if unbekannt := werte - namen:
                raise ValueError(f"Regel {name}: unbekannt in {bedingung}: {sorted(unbekannt)}")
    return Regel(
        name=name,
        weg=Status(eintrag["weg"]),
        hinweis=eintrag["hinweis"],
        begruendung=eintrag["begruendung"],
        wenn=tuple(
            tuple((k, tuple(v) if isinstance(v, list) else v) for k, v in bedingungen.items())
            for bedingungen in alternativen
        ),
    )
