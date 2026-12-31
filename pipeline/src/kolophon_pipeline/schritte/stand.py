"""`stand.json`, immer zuletzt: Der Server zeigt nur Nummern, die darin stehen."""
import uuid

from .. import zeit
from ..kontext import Kontext


def _nummern(k: Kontext) -> dict:
    return {
        feld: max((z["nummer"] for z in k.tabellen.lesen(tabelle)), default=0)
        for feld, tabelle in (("letzte_aenderung", "aenderungen"),
                              ("letzte_rueckmeldung", "rueckmeldungen"))
    }


def anlegen(k: Kontext) -> None:
    """Beim Anlegen der Sammlung, noch ohne Lauf."""
    if k.ablage.stand_lesen(k.sammlung) is None:
        k.ablage.stand_schreiben(
            k.sammlung, {"datenbestand": str(uuid.uuid4()), "stand": None, **_nummern(k)})


def lauf(k: Kontext) -> None:
    alt = k.ablage.stand_lesen(k.sammlung)
    nummern = _nummern(k)
    passt = alt and all(alt[n] == w for n, w in nummern.items())
    if not passt or alt["stand"] is None or k.tabellen.geaendert:
        k.ablage.stand_schreiben(k.sammlung, {
            "datenbestand": alt["datenbestand"] if alt else str(uuid.uuid4()),
            "stand": zeit.schreiben(k.uhr()), **nummern,
        })
