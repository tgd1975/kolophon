"""Status eines Exemplars und die erlaubten Wechsel. Werte wie in contracts/."""
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from .korrekturen import Ereignis, einmalig
from .vormerkung import Entscheidung, Entscheidungsart, unentschieden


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


# Solange ein vorgemerktes Buch unentschieden ist, kommt es in keinen dieser Status
GESPERRT_BIS_ZUR_ENTSCHEIDUNG = frozenset(
    {Status.VERKAUFEN, Status.ANTIQUARIAT, Status.SPENDEN, Status.ABGEGEBEN}
)


@dataclass(frozen=True)
class Wechsel:
    status: Status
    zeitpunkt: datetime
    kennung: str  # auslösendes Ereignis


@dataclass(frozen=True)
class Verlauf:
    status: Status
    wechsel: tuple[Wechsel, ...]
    abgelehnt: tuple[Ereignis, ...]


def wechsel_erlaubt(von: Status, nach: Status) -> bool:
    """Wechsel von Hand. Denselben Status noch einmal zu setzen, ändert nichts."""
    return von == nach or nach in _ERLAUBT[von]


def status_nach_entscheidung(art: Entscheidungsart, weg: Status) -> Status:
    """Status eines besonderen Buchs nach der Entscheidung. `weg` aus `verkauf.verkaufsweg`."""
    if art == Entscheidungsart.DOCH_VERKAUFEN:
        return weg
    if art == Entscheidungsart.ANTIQUARIAT:
        return Status.ANTIQUARIAT
    # behalten, in der Familie weitergeben, Archiv oder Bibliothek anbieten
    return Status.ENTNOMMEN


def status_verlauf(
    ereignisse: Iterable[Ereignis],
    start: Status = Status.OFFEN,
    *,
    hinweise: Collection = (),
    weg: Status = Status.OFFEN,
) -> Verlauf:
    """Status eines Exemplars aus seinen Ereignissen, in der Reihenfolge ihrer Zeitpunkte.

    Zählt die Felder "status", "entscheidung" und "vorgemerkt". `hinweise` sind die aus
    Regeln und KI; sie gelten ohne Zeitpunkt, also von Anfang an. `weg` ist der
    Verkaufsweg für die Entscheidung „doch verkaufen“.
    """
    status, wechsel, abgelehnt = start, [], []
    von_hand = entscheidung = None
    zaehlen = ("status", "entscheidung", "vorgemerkt")
    for ereignis in einmalig(e for e in ereignisse if e.feld in zaehlen):
        nach = None
        if ereignis.feld == "vorgemerkt":
            von_hand = ereignis.zeitpunkt
        elif ereignis.feld == "entscheidung":
            if art := _wert(Entscheidungsart, ereignis.wert):
                entscheidung = Entscheidung(art, ereignis.zeitpunkt)
                # Die Entscheidung setzt den Status auch dort, wo es von Hand nicht geht
                if status not in (Status.ABGEGEBEN, Status.VORHANDEN):
                    nach = status_nach_entscheidung(art, weg)
            else:
                abgelehnt.append(ereignis)
        else:
            ziel = _wert(Status, ereignis.wert)
            gesperrt = (
                ziel != status
                and ziel in GESPERRT_BIS_ZUR_ENTSCHEIDUNG
                and unentschieden(hinweise, von_hand, entscheidung)
            )
            if ziel is None or gesperrt or not wechsel_erlaubt(status, ziel):
                abgelehnt.append(ereignis)
            else:
                nach = ziel
        if nach and nach != status:
            status = nach
            wechsel.append(Wechsel(status, ereignis.zeitpunkt, ereignis.kennung))
    return Verlauf(status, tuple(wechsel), tuple(abgelehnt))


def _wert(aufzaehlung, wert):
    return next((e for e in aufzaehlung if e.value == wert), None)
