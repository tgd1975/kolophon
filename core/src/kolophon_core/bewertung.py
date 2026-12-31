"""Alles zu einem Exemplar auf einmal: Stand, Weg, Status und Freigabe."""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from .besondere import Grund
from .buch import Buch
from .hinweise import Pruefung, gruende_von_hand, vereinigt
from .korrekturen import Angabe, Ereignis, KiAngabe, aktueller_stand
from .schwellen import Schwellen
from .sperre import (
    PRUEFUNG_AUSSTEHT, Freigabe, Sperrangaben, sperrangaben, sperrgrund, status_mit_sperre,
    verkaufsfreigabe,
)
from .status import Status, Verlauf, status_verlauf, wirksamer_status
from .verkauf import verkaufsweg
from .verkaufsregeln import Verkaufsregeln
from .vertragsfelder import gescannte_isbn

# So steht ein Buch in keiner Verkaufsliste mehr: Es bekommt keinen Weg
_OHNE_WEG = frozenset(
    {Status.ZURUECKGEHALTEN, Status.ENTNOMMEN, Status.ABGEGEBEN, Status.VORHANDEN}
)


@dataclass(frozen=True)
class Bewertung:
    stand: Mapping[str, Angabe]  # ohne "paket", solange gesperrt
    gruende: tuple[Grund, ...]  # die Zeilen für `besondere`
    weg: Status | None  # wie `verkauf.weg`: leer, wenn gesperrt, weg oder ohne Regel
    hinweis: str | None  # `verkauf.hinweis`
    begruendung: str  # `verkauf.begruendung`
    verlauf: Verlauf
    angaben: Sperrangaben  # für `isbn_listen`
    status: Status  # anzuzeigen
    freigabe: Freigabe
    isbn_gescannt: str | None


def bewerte_exemplar(
    buch: Buch,
    ki_angaben: Iterable[KiAngabe],
    ereignisse: Iterable[Ereignis],
    pruefung: Pruefung,
    regeln: Verkaufsregeln,
    schwellen: Schwellen,
) -> Bewertung:
    """`buch` aus `vertragsfelder.buch_aus_angaben`, `pruefung` aus `hinweise.alle_gruende`."""
    ereignisse = list(ereignisse)
    stand = aktueller_stand(ki_angaben, ereignisse)
    gruende = vereinigt(pruefung.gruende, gruende_von_hand(ereignisse))
    regel = verkaufsweg(buch, regeln, schwellen)
    # Ohne Prüfung gibt es noch keinen Weg, dem der Status folgen könnte
    folgt = regel.weg if pruefung.geprueft else Status.OFFEN
    verlauf = status_verlauf(ereignisse, weg=folgt)
    angaben = sperrangaben(
        stand, wirksamer_status(verlauf, folgt), gruende, geprueft=pruefung.geprueft
    )
    status = status_mit_sperre(angaben)
    hinweis, weg = None if pruefung.geprueft else PRUEFUNG_AUSSTEHT, None
    if begruendung := sperrgrund(angaben):
        stand.pop("paket", None)  # ins Paket geht es nur über die Freigabe
    elif status in _OHNE_WEG:
        hinweis, begruendung = None, f"Status {status}"
    elif not pruefung.geprueft:
        begruendung = PRUEFUNG_AUSSTEHT
    else:
        hinweis, begruendung = regel.hinweis, regel.begruendung
        weg = regel.weg if regel.regel else None
    return Bewertung(
        stand=stand,
        gruende=gruende,
        weg=weg,
        hinweis=hinweis,
        begruendung=begruendung,
        verlauf=verlauf,
        angaben=angaben,
        status=status,
        freigabe=verkaufsfreigabe(angaben),
        isbn_gescannt=gescannte_isbn(ereignisse),
    )
