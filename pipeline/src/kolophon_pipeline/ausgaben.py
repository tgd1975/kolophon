"""Welche Ausgaben für ein Exemplar in Frage kommen und welche gewählt ist."""
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from kolophon_core.suchfassungen import anderer_band

from . import ids
from .kataloge.basis import NUR_FUER_DIE_WAHL, Suche, satz


@dataclass(frozen=True)
class Wahl:
    kandidaten: tuple[dict, ...] = ()  # Zeilen aus `ausgaben`, wie der Katalog sie reiht
    gewaehlt: int | None = None
    begruendung: str | None = None
    katalogantwort: str | None = None
    # Ausgaben zu Titel und Autor, ein Maß für die Seltenheit. None: nicht oder nicht vollständig
    # gefragt, auch nach einem Treffer zur ISBN: Er nennt immer nur diese eine Ausgabe
    treffer: int | None = None
    # Die Kandidaten fand erst eine lockerere Fassung der Suche: Sie bestätigen die Lesung nicht
    locker: bool = False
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


def _kurz(wert, zeichen: int):
    return wert[:zeichen] if isinstance(wert, str) else wert


def _baende(z: dict, zusatz: Mapping) -> dict:
    """Die Bandangaben einer Ausgabe: die Zählung des Werks und die Nummer in der Reihe."""
    band = ", ".join([*zusatz.get("bandzaehlung", ()), *zusatz.get("teiltitel", ())])
    reihe = " ; ".join(filter(None, (z["reihe"], z["band"])))
    return {n: w for n, w in (("band", band), ("reihe", reihe)) if w}


def _auswahltext(buch: dict, kandidaten: tuple[dict, ...], grenzen: Mapping,
                 zusaetze: list[dict] | None = None) -> str:
    """Gekürzt, damit auch die längsten Angaben unter der Token-Grenze für die Wahl bleiben.

    `grenzen`: `aufgaben.ausgabe_waehlen` aus config/ki.toml. `zusaetze`: je Kandidat, was nur die
    Wahl braucht; nur nach einer lockeren Suche, sonst bleibt der Text Zeichen für Zeichen gleich.
    """
    zeichen = grenzen["zeichen_hoechstens"]
    ausgaben = []
    for platz, z in enumerate(kandidaten):
        eintrag = {n: _kurz(z[n], zeichen.get(n, zeichen["sonst"])) for n in (
            "autoren", "titel", "verlag", "auflage", "erscheinungsjahr", "isbn", "sprache")}
        eintrag["autoren"] = [
            _kurz(a, zeichen["autoren"]) for a in z["autoren"][:grenzen["autoren_je_ausgabe_hoechstens"]]]
        if zusaetze is not None:
            baende = _baende(z, zusaetze[platz])
            eintrag |= {n: _kurz(w, zeichen.get(n, zeichen["sonst"])) for n, w in baende.items()}
        ausgaben.append(eintrag)
    return ids.kanonisch(
        {"buch": {n: _kurz(w, zeichen.get(n, zeichen["sonst"])) for n, w in buch.items()},
         "ausgaben": ausgaben})


def _ausgaben(saetze: tuple[dict, ...]) -> tuple[tuple[dict, ...], list[dict]]:
    """Die Zeilen aus `ausgaben` ohne Doppelte und je Zeile, was nur die Wahl braucht."""
    je = {}
    for roh in saetze:
        z = zeile({n: w for n, w in roh.items() if n not in NUR_FUER_DIE_WAHL})
        je[z["ausgabe"]] = z, {n: roh[n] for n in NUR_FUER_DIE_WAHL if n in roh}
    return tuple(z for z, _ in je.values()), [zusatz for _, zusatz in je.values()]


def _treffer_nach_lockerer(fassung: Suche, index: int | None, anzahl: int) -> int | None:
    """Was die Zahl der Kandidaten einer lockeren Suche über dieses Buch sagt, nach der Wahl."""
    # Keiner ist dieses Buch: nicht gefunden, wie nach der genauen Suche
    if index is None:
        return 0
    # Ohne Autor können mehrere Treffer verschiedene Bücher sein; ein einziger nicht
    return anzahl if fassung.autor or anzahl == 1 else None


def bestimmen(kataloge, hole: Callable, waehle: Callable, *, titel: str | None, autor: str | None,
              verlag: str | None, sprache: str | None, isbn: str | None,
              grenzen: Mapping, isbn_herkunft: str = "gescannten ISBN") -> Wahl:
    """Mit ISBN zuerst nach ihr, sonst nach Titel und Autor; das Modell wählt nur aus der Liste.

    Findet die genaue Suche nach Titel und Autor nichts, folgen lockerere Fassungen. Das Modell
    sieht dabei immer alles Gelesene.

    `hole` fragt die Kataloge oder liefert Gespeichertes, `waehle(eingabe, text, anzahl)` ebenso
    für das Modell.
    """
    if not (isbn or titel):
        return Wahl()
    ordnung = kataloge.sprache_fuer(sprache, isbn)
    if not kataloge.quellen(ordnung):
        return Wahl(abfrage="keine_quelle")
    treffer, vollstaendig, nach_isbn, nach_titel, fassung = None, True, False, False, None
    if isbn:
        treffer, vollstaendig = kataloge.suchen(Suche(isbn=isbn), ordnung, hole)
        nach_isbn = bool(treffer and treffer.saetze)
    if not nach_isbn and titel:
        treffer, auch = kataloge.suchen(Suche(titel=titel, autor=autor), ordnung, hole)
        vollstaendig, nach_titel = vollstaendig and auch, True
        for lockerer in kataloge.fassungen(titel, autor):
            # Nur wenn alle geantwortet haben und nichts da ist; sonst beim nächsten Lauf
            if not vollstaendig or treffer.saetze:
                break
            treffer, vollstaendig = kataloge.suchen(lockerer, ordnung, hole)
            if treffer and treffer.saetze:
                fassung = lockerer
    abfrage = "beantwortet" if vollstaendig else "offen"
    if treffer is None or not (treffer.saetze or vollstaendig):
        return Wahl(abfrage=abfrage)
    kandidaten, zusaetze = _ausgaben(treffer.saetze)
    # Nur eine vollständige Suche nach dem Titel sagt, wie verbreitet ein Buch ist
    wahl = dict(kandidaten=kandidaten, katalogantwort=treffer.katalogantwort,
                treffer=len(kandidaten) if nach_titel and vollstaendig else None, abfrage=abfrage,
                locker=fassung is not None)
    if not kandidaten:
        return Wahl(**wahl)
    if nach_isbn and len(kandidaten) == 1 and kandidaten[0]["isbn"] == isbn:
        return Wahl(**wahl, gewaehlt=0, begruendung=f"Einziger Treffer zur {isbn_herkunft}")
    text = _auswahltext(
        {"titel": titel, "autor": autor, "verlag": verlag, "sprache": sprache, "isbn": isbn}, kandidaten,
        grenzen, zusaetze if fassung else None)
    antwort = waehle(ids.sha256(text), text, len(kandidaten))
    if antwort is None:
        # Solange die Wahl aussteht, sagt eine lockere Suche nichts: Ein Grund „selten“ verschwände nie mehr
        return Wahl(**wahl | ({"treffer": None} if fassung else {}))
    index, begruendung = antwort.daten["index"], antwort.daten["begruendung"]
    if fassung and index is not None:
        z = kandidaten[index]
        if anderer_band(titel, z["titel"], zusaetze[index].get("bandzaehlung", ()), z["reihe"], z["band"]):
            index = begruendung = None  # Ein anderer Band als gelesen gilt nie als bestimmt
    if fassung and wahl["treffer"] is not None:
        wahl["treffer"] = _treffer_nach_lockerer(fassung, index, len(kandidaten))
    return Wahl(**wahl, gewaehlt=index, begruendung=begruendung)
