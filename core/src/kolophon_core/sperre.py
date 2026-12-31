"""Die eine Stelle, die entscheidet, ob ein Exemplar in eine Verkaufsliste darf."""
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from .besondere import Hinweis
from .korrekturen import Angabe
from .status import Status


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


@dataclass(frozen=True)
class Sperrangaben:
    status: Status  # aus den Ereignissen, nicht der von `status_mit_sperre`
    hinweise: tuple[Hinweis, ...] = ()
    vorgemerkt_um: datetime | None = None  # von Hand vorgemerkt
    entscheidung: Entscheidung | None = None


@dataclass(frozen=True)
class Freigabe:
    darf: bool
    grund: str | None = None  # warum nicht


def verkaufsfreigabe(angaben: Sperrangaben) -> Freigabe:
    if angaben.status not in (Status.OFFEN, Status.VERKAUFEN):
        return Freigabe(False, f"Status {angaben.status}")
    von_hand = angaben.vorgemerkt_um
    if entscheidung := angaben.entscheidung:
        if entscheidung.art != Entscheidungsart.DOCH_VERKAUFEN:
            return Freigabe(False, f"Entschieden: {entscheidung.art}")
        # Wer nach der Entscheidung von Hand vormerkt, hat noch etwas gesehen
        if von_hand and von_hand >= entscheidung.zeitpunkt:
            return Freigabe(False, "Nach der Entscheidung von Hand vorgemerkt")
        return Freigabe(True)
    if von_hand:
        return Freigabe(False, "Von Hand vorgemerkt, noch nicht entschieden")
    if angaben.hinweise:
        arten = ", ".join(sorted({h.art for h in angaben.hinweise}))
        return Freigabe(False, f"Vorgemerkt ({arten}), noch nicht entschieden")
    return Freigabe(True)


def status_mit_sperre(angaben: Sperrangaben) -> Status:
    """Der anzuzeigende Status: ein vorgemerktes Buch ohne Entscheidung ist zurückgehalten.

    Das Ergebnis nie wieder als `Sperrangaben.status` hineingeben, sonst gibt keine
    Entscheidung das Buch mehr frei.
    """
    unentschieden = angaben.entscheidung is None or (
        angaben.entscheidung.art == Entscheidungsart.DOCH_VERKAUFEN
    )
    if (angaben.status in (Status.OFFEN, Status.VERKAUFEN) and unentschieden
            and not verkaufsfreigabe(angaben).darf):
        return Status.ZURUECKGEHALTEN
    return angaben.status


def sperrangaben(
    stand: Mapping[str, Angabe], status: Status, hinweise: tuple[Hinweis, ...] = ()
) -> Sperrangaben:
    """Aus dem Stand eines Exemplars (`korrekturen.aktueller_stand`)."""
    vorgemerkt, urteil = stand.get("vorgemerkt"), stand.get("entscheidung")
    return Sperrangaben(
        status,
        tuple(hinweise),
        vorgemerkt.zeitpunkt if vorgemerkt else None,
        Entscheidung(Entscheidungsart(urteil.wert), urteil.zeitpunkt) if urteil else None,
    )
