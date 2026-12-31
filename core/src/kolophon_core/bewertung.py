"""Alles zu einem Exemplar auf einmal: Stand, Weg, Status und Freigabe."""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .besondere import Hinweis
from .buch import Buch
from .hinweise import hinweise_von_hand
from .korrekturen import Angabe, Ereignis, KiAngabe, aktueller_stand
from .schwellen import Schwellen
from .sperre import (
    PRUEFUNG_AUSSTEHT, Freigabe, Sperrangaben, gesperrt, sperrangaben, status_mit_sperre,
    verkaufsfreigabe,
)
from .status import Status, Verlauf, status_verlauf, wirksamer_status
from .verkauf import Verkaufsweg, verkaufsweg
from .verkaufsregeln import Verkaufsregeln


@dataclass(frozen=True)
class Bewertung:
    stand: Mapping[str, Angabe]
    hinweise: tuple[Hinweis, ...]  # die übergebenen und die von Hand
    weg: Verkaufsweg | None  # None, solange gesperrt; ohne Prüfung nur der Hinweis darauf
    verlauf: Verlauf
    angaben: Sperrangaben  # für `isbn_listen`
    status: Status  # anzuzeigen
    freigabe: Freigabe
    isbn_gescannt: str | None


def bewerte_exemplar(
    buch: Buch,
    ki_angaben: Iterable[KiAngabe],
    ereignisse: Iterable[Ereignis],
    hinweise: Iterable[Hinweis],
    regeln: Verkaufsregeln,
    schwellen: Schwellen,
    *,
    geprueft: bool,
) -> Bewertung:
    """`buch` aus `vertragsfelder.buch_aus_angaben`, `hinweise` aus `hinweise.alle_hinweise`.

    `geprueft`: Die Prüfung auf besondere Bücher samt `buch_einordnen` ist gelaufen.
    """
    ereignisse = list(ereignisse)
    stand = aktueller_stand(ki_angaben, ereignisse)
    alle = tuple(hinweise) + hinweise_von_hand(ereignisse)
    if geprueft:
        weg = verkaufsweg(buch, regeln, schwellen)
    else:
        weg = Verkaufsweg(Status.OFFEN, PRUEFUNG_AUSSTEHT, PRUEFUNG_AUSSTEHT, None)
    verlauf = status_verlauf(ereignisse, weg=weg.weg)
    angaben = sperrangaben(stand, wirksamer_status(verlauf, weg.weg), alle, geprueft=geprueft)
    gescannt = stand.get("isbn_gescannt")
    return Bewertung(
        stand=stand,
        hinweise=alle,
        weg=None if gesperrt(angaben) else weg,
        verlauf=verlauf,
        angaben=angaben,
        status=status_mit_sperre(angaben),
        freigabe=verkaufsfreigabe(angaben),
        isbn_gescannt=gescannt.wert if gescannt and gescannt.bestaetigt else None,
    )
