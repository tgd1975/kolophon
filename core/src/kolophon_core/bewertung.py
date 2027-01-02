"""Alles zu einem Exemplar auf einmal: Stand, Weg, Status und Freigabe."""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime

from .besondere import Grund
from .buch import Buch
from .hinweise import Pruefung, gruende_von_hand, vereinigt
from .korrekturen import Angabe, Ereignis, KiAngabe, aktueller_stand
from .schwellen import Schwellen
from .sperre import (
    PRUEFUNG_AUSSTEHT, Freigabe, Sperrangaben, angaben_geaendert,
    geltende_entscheidung, sperrangaben, sperrgrund, status_mit_sperre, verkaufsfreigabe,
    will_doch_verkaufen,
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
    *,
    aufgenommen: datetime | None = None,
    offene: frozenset[str] = frozenset(),
    zurueckgestellt: bool = False,
) -> Bewertung:
    """`buch` aus `vertragsfelder.buch_aus_angaben`, `pruefung` aus `hinweise.alle_gruende`,
    `aufgenommen`: Abschluss der jüngsten Aufnahme des Buchs. `offene`, `zurueckgestellt`: die
    Sperre beim Umstellen, wie in `sperre.Sperrangaben`."""
    ereignisse = list(ereignisse)
    stand = aktueller_stand(ki_angaben, ereignisse)
    gruende = vereinigt(pruefung.gruende, gruende_von_hand(ereignisse))
    regel = verkaufsweg(buch, regeln, schwellen)
    # Was sich nicht prüfen lässt, entscheidet ein Mensch: Sein `doch_verkaufen` ersetzt die
    # Prüfung, aber nur für die Angaben, die er dabei kannte. Solange etwas aussteht, gibt es kein Hindernis
    seit = max(filter(None, (angaben_geaendert(ereignisse), aufgenommen)), default=None)
    geprueft = pruefung.geprueft or (
        bool(pruefung.hindernis) and will_doch_verkaufen(stand, seit=seit))
    # Ohne Prüfung gibt es noch keinen Weg, dem der Status folgen könnte
    folgt = regel.weg if geprueft else Status.OFFEN
    verlauf = status_verlauf(ereignisse, weg=folgt)
    angaben = replace(
        sperrangaben(stand, wirksamer_status(verlauf, folgt), gruende, geprueft=geprueft),
        offene=offene, zurueckgestellt=zurueckgestellt)
    status = status_mit_sperre(angaben)
    hinweis, weg = None if geprueft else pruefung.hindernis or PRUEFUNG_AUSSTEHT, None
    if begruendung := sperrgrund(angaben):
        stand.pop("paket", None)  # ins Paket geht es nur über die Freigabe
        # Wer entschieden hat, dass es nicht verkauft wird, soll nicht zur Freigabe gebeten werden
        if geltende_entscheidung(angaben):  # hier nie `doch_verkaufen`: Das sperrt nicht
            hinweis = None
    elif status in _OHNE_WEG:
        hinweis, begruendung = None, f"Status {status}"
    elif not geprueft:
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
