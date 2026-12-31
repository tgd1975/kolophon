"""Welche Ausgaben für ein Exemplar in Frage kommen und welche gewählt ist."""
from collections.abc import Callable
from dataclasses import dataclass

from . import ids
from .kataloge.basis import Suche, satz

# Spalten einer Ausgabe außer Kennung, Quelle und Katalognummer
FELDER = (
    "autoren", "uebersetzer", "illustratoren", "titel", "originaltitel", "originalsprache", "reihe",
    "band", "verlag", "auflage", "erscheinungsjahr", "druckjahr", "isbn", "sprache",
    "originalschreibweise", "umschrift", "themen", "orte", "reihe_baende",
)


@dataclass(frozen=True)
class Wahl:
    kandidaten: tuple[dict, ...] = ()  # Zeilen aus `ausgaben`, wie der Katalog sie reiht
    gewaehlt: int | None = None
    begruendung: str | None = None
    katalogantwort: str | None = None
    treffer: int | None = None  # None: nicht oder nicht vollständig gefragt
    # Wie weit die Kataloge sind: keine_suche (weder Titel noch ISBN), keine_quelle (keiner für
    # die Sprache), offen (angefragt oder gescheitert), beantwortet
    abfrage: str = "keine_suche"


def zeile(saetze: dict) -> dict:
    """Die Kennung folgt aus Quelle und Katalognummer, sonst aus dem Inhalt."""
    nummer = saetze["katalognummer"] or ids.sha256(ids.kanonisch(saetze))
    return {"ausgabe": ids.kennung("ausgabe", saetze["quelle"], nummer), **saetze}


def von_hand(exemplar: str, werte: dict) -> dict:
    """Die eigene Ausgabe eines korrigierten Exemplars."""
    felder = {n: v for n, v in werte.items() if n not in ("isbn", "originalschreibweise", "umschrift")}
    ergebnis = satz("hand", None, **felder, isbns=[werte["isbn"]] if werte.get("isbn") else [])
    ergebnis["reihe_baende"] = werte.get("reihe_baende")
    return {"ausgabe": ids.kennung("ausgabe", "hand", exemplar), **ergebnis}


def bestimmen(kataloge, hole: Callable, waehle: Callable, *, titel: str | None, autor: str | None,
              verlag: str | None, sprache: str | None, isbn: str | None,
              isbn_herkunft: str = "gescannten ISBN") -> Wahl:
    """Mit ISBN zuerst nach ihr, sonst nach Titel und Autor; das Modell wählt nur aus der Liste.

    `hole` fragt die Kataloge oder liefert Gespeichertes, `waehle(eingabe, text, anzahl)` ebenso
    für das Modell.
    """
    if not (isbn or titel):
        return Wahl()
    if not kataloge.quellen(sprache):
        return Wahl(abfrage="keine_quelle")
    treffer, vollstaendig, nach_isbn = None, True, False
    if isbn:
        treffer, vollstaendig = kataloge.suchen(Suche(isbn=isbn), sprache, hole)
        nach_isbn = bool(treffer and treffer.saetze)
    if not nach_isbn and titel:
        treffer, auch = kataloge.suchen(Suche(titel=titel, autor=autor), sprache, hole)
        vollstaendig = vollstaendig and auch
    abfrage = "beantwortet" if vollstaendig else "offen"
    if treffer is None or not (treffer.saetze or vollstaendig):
        return Wahl(abfrage=abfrage)
    kandidaten = tuple({z["ausgabe"]: z for z in map(zeile, treffer.saetze)}.values())
    wahl = dict(kandidaten=kandidaten, katalogantwort=treffer.katalogantwort, treffer=len(kandidaten),
                abfrage=abfrage)
    if not kandidaten:
        return Wahl(**wahl)
    if nach_isbn and len(kandidaten) == 1 and kandidaten[0]["isbn"] == isbn:
        return Wahl(**wahl, gewaehlt=0, begruendung=f"Einziger Treffer zur {isbn_herkunft}")
    text = ids.kanonisch({
        "buch": {"titel": titel, "autor": autor, "verlag": verlag, "sprache": sprache, "isbn": isbn},
        "ausgaben": [
            {n: z[n] for n in ("autoren", "titel", "verlag", "auflage", "erscheinungsjahr", "isbn",
                               "sprache")}
            for z in kandidaten
        ],
    })
    antwort = waehle(ids.sha256(text), text, len(kandidaten))
    if antwort is None or antwort.daten["index"] is None:
        return Wahl(**wahl, begruendung=antwort and antwort.daten["begruendung"])
    return Wahl(**wahl, gewaehlt=antwort.daten["index"], begruendung=antwort.daten["begruendung"])
