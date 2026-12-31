"""Wann ein Buch vorgemerkt und noch unentschieden ist (Entscheidung 0013, contracts/)."""
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from .besondere import Art


class Entscheidungsart(StrEnum):
    BEHALTEN = "behalten"
    FAMILIE = "familie"
    ANTIQUARIAT = "antiquariat"
    ARCHIV_BIBLIOTHEK = "archiv_bibliothek"
    DOCH_VERKAUFEN = "doch_verkaufen"


@dataclass(frozen=True)
class Entscheidung:
    """Was ein Mensch entschieden hat."""

    art: Entscheidungsart
    zeitpunkt: datetime
    arten: frozenset[str] = frozenset()  # Arten der Gründe, die er dabei gesehen hat


def entscheidung_aus(wert, zeitpunkt: datetime) -> Entscheidung | None:
    """Aus dem Wert des Felds "entscheidung". Unbekanntes heißt „nicht entschieden“."""
    wert = wert if isinstance(wert, tuple) else (wert, None)
    if len(wert) != 2 or wert[0] not in tuple(Entscheidungsart):
        return None
    arten = wert[1] if isinstance(wert[1], tuple) else ()
    return Entscheidung(
        Entscheidungsart(wert[0]), zeitpunkt, frozenset(a for a in arten if a in tuple(Art))
    )


def deckt(entscheidung: Entscheidung | None, art: str) -> bool:
    """Trägt ein Grund dieser Art die Entscheidung?

    „Doch verkaufen“ gilt nur für die genannten Arten, auch für spätere Gründe davon. Alle
    anderen Entscheidungen gelten für das ganze Buch.
    """
    if entscheidung is None:
        return False
    return entscheidung.art != Entscheidungsart.DOCH_VERKAUFEN or art in entscheidung.arten


def unentschieden(
    arten: Collection[str],
    vorgemerkt_um: datetime | None,
    vorgemerkt_art: str,
    entscheidung: Entscheidung | None,
) -> bool:
    """`arten`: die der Hinweise. `vorgemerkt_um`: die jüngste Vormerkung von Hand."""
    if vorgemerkt_um is not None:
        arten = {*arten, vorgemerkt_art}
        # Wer danach noch einmal vormerkt, hat noch etwas gesehen
        if entscheidung and vorgemerkt_um >= entscheidung.zeitpunkt:
            return True
    return not all(deckt(entscheidung, art) for art in arten)
