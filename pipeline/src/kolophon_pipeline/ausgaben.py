"""Welche Ausgaben für ein Exemplar in Frage kommen und welche gewählt ist."""
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from kolophon_core.ausstattung import einband, hoehe_cm, seiten
from kolophon_core.bandvergleich import anderer_band

from . import ids
from .kataloge.basis import NICHT_IN_DER_TABELLE, NUR_FUER_DIE_WAHL, Suche, satz


@dataclass(frozen=True)
class Wahl:
    kandidaten: tuple[dict, ...] = ()  # Zeilen aus `ausgaben`, wie der Katalog sie reiht
    gewaehlt: int | None = None
    begruendung: str | None = None
    katalogantwort: str | None = None
    # Die Kandidaten fand erst eine lockerere Fassung der Suche: Sie bestätigen die Lesung nicht
    locker: bool = False
    # Wie weit die Kataloge sind: keine_suche (weder Titel noch ISBN), keine_quelle (keiner für
    # die Sprache), offen (angefragt oder gescheitert), beantwortet
    abfrage: str = "keine_suche"
    weitere: bool = False  # der Katalog nennt mehr Treffer als die `kandidaten`


def zeile(saetze: dict) -> dict:
    """Die Kennung folgt aus Quelle und Katalognummer, sonst aus dem Inhalt."""
    nummer = saetze["katalognummer"] or ids.sha256(ids.kanonisch(saetze))
    return {"ausgabe": ids.kennung("ausgabe", saetze["quelle"], nummer), **saetze}


def _spalten(roh: dict) -> dict:
    """Ein Katalogsatz ohne das, was nicht in die Tabelle geht."""
    return {n: w for n, w in roh.items() if n not in NICHT_IN_DER_TABELLE}


def ausstattungen(saetze: Iterable[dict], kataloge: Mapping) -> dict[str, dict]:
    """Je Ausgabe, woran man sie erkennt: `einband`, `seiten`, `hoehe_cm`, nur was bekannt ist.

    Alle Antworten über denselben Katalogsatz zählen zusammen; widersprechen sie sich, bleibt das
    Feld leer. `kataloge`: config/kataloge.toml mit den Wörtern für den Einband je Katalog.
    """
    je: dict[str, tuple[str, dict[str, list[str]]]] = {}
    for roh in saetze:
        if stellen := roh.get("ausstattung"):
            z = zeile(_spalten(roh))
            _, alle = je.setdefault(z["ausgabe"], (z["quelle"], {}))
            for name, werte in stellen.items():
                alle.setdefault(name, []).extend(werte)
    ergebnis = {}
    for ausgabe, (quelle, alle) in je.items():
        bekannt = {
            "einband": einband(alle.get("einband", ()), kataloge[quelle].get("einband", {})),
            "seiten": seiten(alle.get("umfang", ())),
            "hoehe_cm": hoehe_cm(alle.get("masse", ())),
        }
        ergebnis[ausgabe] = {n: w for n, w in bekannt.items() if w is not None}
    return ergebnis


def von_hand(exemplar: str, werte: dict) -> dict:
    """Die eigene Ausgabe eines korrigierten Exemplars."""
    felder = {n: v for n, v in werte.items() if n not in ("isbn", "originalschreibweise", "umschrift")}
    ergebnis = satz("hand", None, **felder, isbns=[werte["isbn"]] if werte.get("isbn") else [])
    ergebnis["reihe_baende"] = werte.get("reihe_baende")
    return {"ausgabe": ids.kennung("ausgabe", "hand", exemplar), **ergebnis}


def _kurz(wert, zeichen: int):
    return wert[:zeichen] if isinstance(wert, str) else wert


def _unterscheidendes(z: dict, zusatz: Mapping) -> dict:
    """Was gleichnamige Ausgaben unterscheidet: Untertitel, die Zählung des Werks und die Nummer in
    der Reihe."""
    band = ", ".join([*zusatz.get("bandzaehlung", ()), *zusatz.get("teiltitel", ())])
    reihe = " ; ".join(filter(None, (z["reihe"], z["band"])))
    untertitel = ", ".join(zusatz.get("untertitel", ()))
    return {n: w for n, w in (("untertitel", untertitel), ("band", band), ("reihe", reihe)) if w}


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
            mehr = _unterscheidendes(z, zusaetze[platz])
            eintrag |= {n: _kurz(w, zeichen.get(n, zeichen["sonst"])) for n, w in mehr.items()}
        ausgaben.append(eintrag)
    return ids.kanonisch(
        {"buch": {n: _kurz(w, zeichen.get(n, zeichen["sonst"])) for n, w in buch.items()},
         "ausgaben": ausgaben})


def _ausgaben(saetze: tuple[dict, ...]) -> tuple[tuple[dict, ...], list[dict]]:
    """Die Zeilen aus `ausgaben` ohne Doppelte und je Zeile, was nur die Wahl braucht."""
    je = {}
    for roh in saetze:
        z = zeile(_spalten(roh))
        je[z["ausgabe"]] = z, {n: roh[n] for n in NUR_FUER_DIE_WAHL if n in roh}
    return tuple(z for z, _ in je.values()), [zusatz for _, zusatz in je.values()]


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
    treffer, vollstaendig, nach_isbn, fassung = None, True, False, None
    if isbn:
        treffer, vollstaendig = kataloge.suchen(Suche(isbn=isbn), ordnung, hole)
        nach_isbn = bool(treffer and treffer.saetze)
    if not nach_isbn and titel:
        treffer, auch = kataloge.suchen(Suche(titel=titel, autor=autor), ordnung, hole)
        vollstaendig = vollstaendig and auch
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
    wahl = dict(kandidaten=kandidaten, katalogantwort=treffer.katalogantwort, abfrage=abfrage,
                locker=fassung is not None, weitere=treffer.weitere)
    if not kandidaten:
        return Wahl(**wahl)
    if nach_isbn and len(kandidaten) == 1 and kandidaten[0]["isbn"] == isbn:
        return Wahl(**wahl, gewaehlt=0, begruendung=f"Einziger Treffer zur {isbn_herkunft}")
    text = _auswahltext(
        {"titel": titel, "autor": autor, "verlag": verlag, "sprache": sprache, "isbn": isbn}, kandidaten,
        grenzen, zusaetze if fassung else None)
    antwort = waehle(ids.sha256(text), text, len(kandidaten))
    if antwort is None:
        return Wahl(**wahl)
    index, begruendung = antwort.daten["index"], antwort.daten["begruendung"]
    if fassung and index is not None and anderer_band(titel, kandidaten[index] | zusaetze[index]):
        index = begruendung = None  # Ein anderer Band als gelesen gilt nie als bestimmt
    return Wahl(**wahl, gewaehlt=index, begruendung=begruendung)
