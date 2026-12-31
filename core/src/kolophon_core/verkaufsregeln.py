"""Regelleser für config/verkaufsregeln.toml. Er bekommt das eingelesene Wörterbuch."""
from collections.abc import Mapping
from dataclasses import dataclass

from .status import Status

BEDINGUNGEN = frozenset({"isbn", "fremdsprachig", "gattung", "merkmal", "jahr_vor"})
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
    return Verkaufsregeln(
        hauptsprache=daten["hauptsprache"],
        blockgroesse=daten["isbn_liste"]["blockgroesse"],
        merkmale=dict(daten["merkmale"]),
        regeln=tuple(map(_regel, daten["regel"])),
    )


def _regel(eintrag: Mapping) -> Regel:
    name = eintrag["name"]
    if eintrag["weg"] not in WEGE:
        raise ValueError(f"Regel {name}: unbekannter Weg {eintrag['weg']}")
    alternativen = eintrag["wenn"]
    if not alternativen or not all(alternativen):
        raise ValueError(f"Regel {name}: ohne Bedingung")
    for bedingungen in alternativen:
        if unbekannt := set(bedingungen) - BEDINGUNGEN:
            raise ValueError(f"Regel {name}: unbekannte Bedingung {sorted(unbekannt)}")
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
