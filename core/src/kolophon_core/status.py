"""Status eines Exemplars und die erlaubten Wechsel. Werte wie in contracts/."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from .besondere import art_der_vormerkung
from .korrekturen import Ereignis, einmalig
from .vormerkung import Entscheidung, Entscheidungsart, entscheidung_aus, unentschieden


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


def wechsel_erlaubt(von: Status, nach: Status, anfang: Status = Status.OFFEN) -> bool:
    """Wechsel von Hand. Denselben Status noch einmal zu setzen, ändert nichts.

    Ein jüngerer Status von Hand gilt (contracts/); die Sperre besonderer Bücher hebt er
    nicht auf. Abgegeben nimmt nur ein Mensch zurück, und nur auf den Anfangsstatus des
    Zwecks: „offen“ beim Auflösen, „vorhanden“ in der Bibliothek.
    """
    if von == nach:
        return True
    if von == Status.ABGEGEBEN:
        return nach == anfang
    if von == Status.VORHANDEN:
        return nach == Status.ABGEGEBEN
    return nach in _IM_UMLAUF | {Status.ABGEGEBEN}


def passt_zum_zweck(status: Status, zweck: str) -> bool:
    """Eine Bibliothek kennt nur „vorhanden“ und „abgegeben“, ein Verkauf kein „vorhanden“."""
    if zweck == "bibliothek":
        return status in (Status.VORHANDEN, Status.ABGEGEBEN)
    return status != Status.VORHANDEN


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
    marken: list[tuple[datetime, str, datetime]] = []  # von Hand: wann, Art, eingetroffen
    entscheidung = None
    zaehlen = ("status", "entscheidung", "vorgemerkt")
    for ereignis in einmalig(e for e in ereignisse if e.feld in zaehlen):
        nach = None
        if ereignis.feld == "vorgemerkt":
            marken.append(
                (ereignis.zeitpunkt, art_der_vormerkung(ereignis.wert), _eingang(ereignis)))
        elif ereignis.feld == "entscheidung":
            # Eine unbekannte Entscheidung heißt: nicht entschieden
            entscheidung = entscheidung_aus(ereignis.wert, ereignis.zeitpunkt)
            if entscheidung is None:
                abgelehnt.append(ereignis)
            elif status not in (Status.ABGEGEBEN, Status.VORHANDEN):
                # Die Entscheidung setzt den Status auch dort, wo es von Hand nicht geht
                if not _offen(marken, entscheidung):
                    nach, von_hand = status_nach_entscheidung(entscheidung.art, weg), True
        else:
            ziel = next((s for s in Status if s.value == ereignis.wert), None)
            bekannt = marken
            if ziel == Status.ABGEGEBEN:
                # Der Server hat es angenommen: Was erst später eintraf, nimmt es nicht zurück
                bekannt = [m for m in marken if m[2] <= _eingang(ereignis)]
            gesperrt = ziel != status and (
                (ziel in GESPERRT_BIS_ZUR_ENTSCHEIDUNG and _offen(bekannt, entscheidung))
                or (ziel == Status.VERKAUFEN and entscheidung is not None
                    and entscheidung.art != Entscheidungsart.DOCH_VERKAUFEN)
            )
            if ziel is None or gesperrt or not wechsel_erlaubt(status, ziel, start):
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
    zeitpunkt, art, _ = max(marken)
    return unentschieden({a for _, a, _ in marken}, zeitpunkt, art, entscheidung)


def _eingang(ereignis: Ereignis) -> datetime:
    """Ohne Angabe gilt ein Ereignis als sofort beim Server."""
    return ereignis.empfangen or ereignis.zeitpunkt
