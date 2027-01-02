"""Nummerierte Einträge: ein neuer nur, wenn sich `daten` oder `geloescht` ändern (contracts/)."""
import kolophon_contracts as vertrag

from .. import ids, zeit
from ..kontext import Kontext

_SCHEMA = {"rueckmeldungen": "api/Rueckmeldung", "aenderungen": "api/Aenderung"}


def letzte(k: Kontext) -> dict[str, int]:
    """Die höchsten vergebenen Nummern, 0 ohne."""
    return {
        feld: max((z["nummer"] for z in k.tabellen.lesen(tabelle)), default=0)
        for feld, tabelle in (("letzte_aenderung", "aenderungen"),
                              ("letzte_rueckmeldung", "rueckmeldungen"))
    }


def fortschreiben(k: Kontext, tabelle: str, soll: list[tuple]) -> None:
    """`soll`: je Eintrag (art, kennung, zeitpunkt, daten), in der Reihenfolge der Nummern.

    Was früher gemeldet war und nicht mehr vorkommt, wird als gelöscht gemeldet.
    """
    zeilen = sorted(k.tabellen.lesen(tabelle), key=lambda z: z["nummer"])
    zuletzt = {(z["art"], z["kennung"]): z for z in zeilen}
    nummer = zeilen[-1]["nummer"] if zeilen else 0
    neu, gemeldet = [], set()

    def anhaengen(art, kennung, wann, daten):
        nonlocal nummer
        eintrag = {"nummer": nummer + 1, "zeitpunkt": zeit.schreiben(wann), "art": art,
                   "kennung": kennung, "geloescht": daten is None, "daten": daten}
        # Lieber hier abbrechen als etwas melden, das die App nicht lesen kann
        vertrag.pruefe(_SCHEMA[tabelle], eintrag)
        nummer += 1
        neu.append({"nummer": nummer, "art": art, "kennung": kennung, "geloescht": daten is None,
                    "daten": None if daten is None else ids.kanonisch(daten), "zeitpunkt": wann})

    for art, kennung, wann, daten in soll:
        gemeldet.add((art, kennung))
        alt = zuletzt.get((art, kennung))
        if alt is None or alt["geloescht"] or alt["daten"] != ids.kanonisch(daten):
            anhaengen(art, kennung, wann, daten)
    for (art, kennung), alt in sorted(zuletzt.items()):
        if (art, kennung) not in gemeldet and not alt["geloescht"]:
            anhaengen(art, kennung, alt["zeitpunkt"], None)
    k.tabellen.anhaengen(tabelle, neu)
