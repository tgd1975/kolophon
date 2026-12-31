"""Was mit einem vorgemerkten Buch geschehen darf.

`verkaufsfreigabe` ist die eine Stelle, die entscheidet, ob ein Exemplar in eine
Verkaufsliste oder ein Paket darf.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from .besondere import Hinweis
from .ereignisse import Ereignisart
from .korrekturen import Angabe
from .status import GESPERRT_BIS_ZUR_ENTSCHEIDUNG, Status
from .vormerkung import Entscheidung, Entscheidungsart, unentschieden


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
    entscheidung = angaben.entscheidung
    if entscheidung and entscheidung.art != Entscheidungsart.DOCH_VERKAUFEN:
        return Freigabe(False, f"Entschieden: {entscheidung.art}")
    if not _unentschieden(angaben):
        return Freigabe(True)
    if entscheidung:
        return Freigabe(False, "Nach der Entscheidung von Hand vorgemerkt")
    if angaben.vorgemerkt_um:
        return Freigabe(False, "Von Hand vorgemerkt, noch nicht entschieden")
    arten = ", ".join(sorted({h.art for h in angaben.hinweise}))
    return Freigabe(False, f"Vorgemerkt ({arten}), noch nicht entschieden")


def status_mit_sperre(angaben: Sperrangaben) -> Status:
    """Der anzuzeigende Status: ein vorgemerktes Buch ohne Entscheidung ist zurückgehalten.

    Entnommen und abgegeben bleiben. Das Ergebnis nie wieder als `Sperrangaben.status`
    hineingeben, sonst gibt keine Entscheidung das Buch mehr frei.
    """
    haelt = (GESPERRT_BIS_ZUR_ENTSCHEIDUNG - {Status.ABGEGEBEN}) | {Status.OFFEN}
    if angaben.status in haelt and _unentschieden(angaben):
        return Status.ZURUECKGEHALTEN
    return angaben.status


def ablehnungsgrund(art: str, daten: Mapping, angaben: Sperrangaben) -> str | None:
    """Für den Server: "vorgemerkt", wenn er dieses Ereignis abweisen muss, sonst None.

    `art` und `daten` wie im Ereignis des Vertrags, `angaben` zum betroffenen Exemplar.
    """
    art = Ereignisart(art)
    gesperrt = (
        art == Ereignisart.ANKAUF_GEMELDET
        # Aus einem Paket herausnehmen geht immer
        or (art == Ereignisart.PAKET_ZUGEORDNET and daten["paket"] is not None)
        or (art == Ereignisart.STATUS_GEAENDERT
            and daten["status"] in GESPERRT_BIS_ZUR_ENTSCHEIDUNG)
    )
    return "vorgemerkt" if gesperrt and _unentschieden(angaben) else None


def _unentschieden(angaben: Sperrangaben) -> bool:
    return unentschieden(angaben.hinweise, angaben.vorgemerkt_um, angaben.entscheidung)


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
