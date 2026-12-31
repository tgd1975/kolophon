"""Wann ein Buch vorgemerkt und noch unentschieden ist (Entscheidung 0013)."""
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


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


def unentschieden(
    hinweise: Collection, vorgemerkt_um: datetime | None, entscheidung: Entscheidung | None
) -> bool:
    """Eine Entscheidung deckt alle Hinweise und jede Vormerkung von Hand, die älter ist."""
    if entscheidung:
        # Wer danach von Hand vormerkt, hat noch etwas gesehen
        return vorgemerkt_um is not None and vorgemerkt_um >= entscheidung.zeitpunkt
    return vorgemerkt_um is not None or bool(hinweise)
