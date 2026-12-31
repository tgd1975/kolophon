"""Status eines Exemplars und die erlaubten Wechsel. Werte wie in contracts/."""
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from .korrekturen import Ereignis, einmalig


class Status(StrEnum):
    OFFEN = "offen"
    ZURUECKGEHALTEN = "zurueckgehalten"
    VERKAUFEN = "verkaufen"
    ANTIQUARIAT = "antiquariat"
    SPENDEN = "spenden"
    ENTNOMMEN = "entnommen"
    ABGEGEBEN = "abgegeben"
    VORHANDEN = "vorhanden"  # nur Bibliothek


_IM_UMLAUF = {Status.OFFEN, Status.ZURUECKGEHALTEN, Status.VERKAUFEN, Status.ANTIQUARIAT,
              Status.SPENDEN, Status.ENTNOMMEN}
_ERLAUBT = {
    Status.OFFEN: _IM_UMLAUF,
    Status.ZURUECKGEHALTEN: _IM_UMLAUF,
    Status.VERKAUFEN: _IM_UMLAUF | {Status.ABGEGEBEN},
    Status.ANTIQUARIAT: _IM_UMLAUF | {Status.ABGEGEBEN},
    Status.SPENDEN: _IM_UMLAUF | {Status.ABGEGEBEN},
    # Wieder zurücklegen, oder selbst weitergeben
    Status.ENTNOMMEN: {Status.OFFEN, Status.ABGEGEBEN},
    # Das Buch ist weg
    Status.ABGEGEBEN: set(),
    Status.VORHANDEN: {Status.ABGEGEBEN},
}


@dataclass(frozen=True)
class Verlauf:
    status: Status
    wechsel: tuple[Ereignis, ...]
    abgelehnt: tuple[Ereignis, ...]


def wechsel_erlaubt(von: Status, nach: Status) -> bool:
    """Denselben Status noch einmal zu setzen, ist immer erlaubt und ändert nichts."""
    return von == nach or nach in _ERLAUBT[von]


def status_verlauf(ereignisse: Iterable[Ereignis], start: Status = Status.OFFEN) -> Verlauf:
    """Status eines Exemplars aus seinen Ereignissen, in der Reihenfolge ihrer Zeitpunkte."""
    status, wechsel, abgelehnt = start, [], []
    for ereignis in einmalig(e for e in ereignisse if e.feld == "status"):
        nach = next((s for s in Status if s.value == ereignis.wert), None)
        if nach is None or not wechsel_erlaubt(status, nach):
            abgelehnt.append(ereignis)
        elif nach != status:
            status = nach
            wechsel.append(ereignis)
    return Verlauf(status, tuple(wechsel), tuple(abgelehnt))
