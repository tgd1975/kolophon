"""Durchgänge: Regalaufnahmen, zwischen denen nie länger als die Pause vergeht, und was sie belegen
(contracts/, „Umgestellt oder doppelt“, Begriffe und Regel 4)."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True)
class Aufnahme:
    """Eine Regalaufnahme. `ganzer_kasten`: `art: kasten`, sonst zeigt sie das Fach `boden`."""

    aufnahme: str
    kasten: str
    boden: str | None
    begonnen: datetime
    abgeschlossen: datetime
    ganzer_kasten: bool = False
    fertig: bool = True

    def zeigt(self, kasten: str, boden: str | None) -> bool:
        """Ob sie das Fach zeigt; ohne Fach: ob sie den ganzen Kasten zeigt."""
        if self.kasten != kasten:
            return False
        return self.ganzer_kasten or boden is not None and self.boden in (boden, None)


def durchgaenge(aufnahmen: Iterable[Aufnahme], pause: timedelta) -> dict[str, int]:
    """Je Aufnahme die Nummer ihres Durchgangs."""
    ergebnis: dict[str, int] = {}
    nummer, bis = 0, None
    for a in sorted(aufnahmen, key=lambda a: (a.begonnen, a.abgeschlossen, a.aufnahme)):
        if bis is not None and a.begonnen - bis > pause:
            nummer += 1
        ergebnis[a.aufnahme] = nummer
        bis = a.abgeschlossen if bis is None else max(bis, a.abgeschlossen)
    return ergebnis
