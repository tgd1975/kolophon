"""Besondere Bücher (Entscheidung 0013). Nur ein Mensch merkt vor, ein Geldwert kommt nie vor."""
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class Art(StrEnum):
    PERSOENLICH = "persoenlich"
    BIBLIOPHIL = "bibliophil"
    HISTORISCH = "historisch"
    REGIONAL = "regional_thematisch"
    SELTEN = "selten"
    ZUSAMMENHANG = "zusammenhang"
    GELD = "geld"
    UNBESTIMMT = "unbestimmt"  # von Hand vorgemerkt ohne Angabe


def art_der_vormerkung(wert) -> Art:
    """Aus dem Wert des Felds "vorgemerkt": (art_des_werts, grund)."""
    art = wert[0] if isinstance(wert, tuple) and wert else None
    return Art(art) if art in tuple(Art) else Art.UNBESTIMMT


@dataclass(frozen=True)
class Grund:
    """Eine Zeile aus `besondere`, ohne Buch und Entscheidung. Sie verschwindet nie."""

    art: str  # `art_des_werts`
    zeitpunkt: datetime  # der Eingabe, aus der der Grund zuerst folgte
    quelle: str  # hand; regel: vom zweiten Exemplar
    ausloeser: str  # mit Exemplar und Quelle der Schlüssel der Zeile
    grund: str | None = None
    beleg: str | None = None
    sicherheit: float | None = None
