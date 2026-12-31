"""Status eines Exemplars und die erlaubten Wechsel. Werte wie in contracts/."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from .besondere import art_der_vormerkung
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
    # Ohne Status von Hand steht ein Buch über den Weg der Regeln schon in der Liste
    Status.OFFEN: _IM_UMLAUF | {Status.ABGEGEBEN},
    # Solange die Sperre gilt, verhindert sie das Abgeben, siehe GESPERRT_BIS_ZUR_ENTSCHEIDUNG
    Status.ZURUECKGEHALTEN: _IM_UMLAUF | {Status.ABGEGEBEN},
    Status.VERKAUFEN: _IM_UMLAUF | {Status.ABGEGEBEN},
    Status.ANTIQUARIAT: _IM_UMLAUF | {Status.ABGEGEBEN},
    Status.SPENDEN: _IM_UMLAUF | {Status.ABGEGEBEN},
    # Zurücklegen, weitergeben oder doch verkaufen, auch nach einer Entscheidung (contracts/: Ein
    # jüngerer Status von Hand gilt). Die Sperre besonderer Bücher hebt das nicht auf.
    Status.ENTNOMMEN: _IM_UMLAUF | {Status.ABGEGEBEN},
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
    von_hand: bool  # ein Mensch hat einen Status gesetzt oder entschieden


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


def wirksamer_status(verlauf: Verlauf, weg: Status) -> Status:
    """Solange kein Mensch einen Status gesetzt hat, folgt er dem Verkaufsweg."""
    if not verlauf.von_hand and verlauf.status == Status.OFFEN:
        return weg
    return verlauf.status


def status_verlauf(
    ereignisse: Iterable[Ereignis], start: Status = Status.OFFEN, *, weg: Status = Status.OFFEN
) -> Verlauf:
    """Status eines Exemplars aus seinen Ereignissen, in der Reihenfolge ihrer Zeitpunkte.

    Zählt die Felder "status", "entscheidung" und "vorgemerkt". Hinweise aus Regeln und KI
    zählen hier nicht: Sie wirken nie rückwirkend auf das, was ein Mensch schon getan hat
    (die Sperre selbst: `sperre.status_mit_sperre`). `weg` ist der Verkaufsweg für die
    Entscheidung „doch verkaufen“.
    """
    status, wechsel, abgelehnt, von_hand = start, [], [], False
    marken: list[tuple[datetime, str]] = []  # Vormerkungen von Hand: wann und welche Art
    entscheidung = None
    zaehlen = ("status", "entscheidung", "vorgemerkt")
    for ereignis in einmalig(e for e in ereignisse if e.feld in zaehlen):
        nach = None
        if ereignis.feld == "vorgemerkt":
            marken.append((ereignis.zeitpunkt, art_der_vormerkung(ereignis.wert)))
        elif ereignis.feld == "entscheidung":
            # Eine unbekannte Entscheidung heißt: nicht entschieden
            entscheidung = _entscheidung(ereignis)
            if entscheidung is None:
                abgelehnt.append(ereignis)
            elif status not in (Status.ABGEGEBEN, Status.VORHANDEN):
                # Die Entscheidung setzt den Status auch dort, wo es von Hand nicht geht
                if not _offen(marken, entscheidung):
                    nach, von_hand = status_nach_entscheidung(entscheidung.art, weg), True
        else:
            ziel = _wert(Status, ereignis.wert)
            gesperrt = ziel != status and (
                (ziel in GESPERRT_BIS_ZUR_ENTSCHEIDUNG and _offen(marken, entscheidung))
                or (ziel == Status.VERKAUFEN and entscheidung is not None
                    and entscheidung.art != Entscheidungsart.DOCH_VERKAUFEN)
            )
            if ziel is None or gesperrt or not wechsel_erlaubt(status, ziel):
                abgelehnt.append(ereignis)
            else:
                nach, von_hand = ziel, True
        if nach and nach != status:
            status = nach
            wechsel.append(Wechsel(status, ereignis.zeitpunkt, ereignis.kennung))
    return Verlauf(status, tuple(wechsel), tuple(abgelehnt), von_hand)


def _offen(marken: list, entscheidung: Entscheidung | None) -> bool:
    """Ist eine Vormerkung von Hand noch nicht entschieden?"""
    if not marken:
        return False
    zeitpunkt, art = max(marken)
    return unentschieden({a for _, a in marken}, zeitpunkt, art, entscheidung)


def _entscheidung(ereignis: Ereignis) -> Entscheidung | None:
    wert = ereignis.wert if isinstance(ereignis.wert, tuple) else (ereignis.wert, None)
    art = _wert(Entscheidungsart, wert[0]) if len(wert) == 2 else None
    if art is None:
        return None
    arten = wert[1] if isinstance(wert[1], tuple) else ()
    return Entscheidung(art, ereignis.zeitpunkt, frozenset(a for a in arten if isinstance(a, str)))


def _wert(aufzaehlung, wert):
    return next((e for e in aufzaehlung if e.value == wert), None)
