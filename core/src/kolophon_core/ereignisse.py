"""Ereignisse aus der App (contracts/ereignisse) als Angaben je Exemplar."""
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import StrEnum

from .isbn import isbn13
from .korrekturen import Ereignis, einmalig
from .vormerkung import Entscheidungsart


class Ereignisart(StrEnum):
    AUSGABE_BESTAETIGT = "ausgabe_bestaetigt"
    ANGABE_KORRIGIERT = "angabe_korrigiert"
    ISBN_GESCANNT = "isbn_gescannt"
    FREIGEGEBEN = "freigegeben"
    VORGEMERKT = "vorgemerkt"
    ENTSCHEIDUNG_BESONDERS = "entscheidung_besonders"
    STATUS_GEAENDERT = "status_geaendert"
    STANDORT_GEAENDERT = "standort_geaendert"
    ANKAUF_GEMELDET = "ankauf_gemeldet"
    PAKET_ZUGEORDNET = "paket_zugeordnet"
    REGAL_BESCHRIEBEN = "regal_beschrieben"
    REGAL_ENTFERNT = "regal_entfernt"
    DOCH_ZWEI_BUECHER = "doch_zwei_buecher"
    UMSTELLUNG_GEKLAERT = "umstellung_geklaert"


# Der Regalplan (`regalplan`) betrifft kein Buch
REGAL_ARTEN = (Ereignisart.REGAL_BESCHRIEBEN, Ereignisart.REGAL_ENTFERNT)
# Betreffen keine Angaben am Buch: Das Umstellen (`umstellen`) wertet sie aus
UMSTELL_ARTEN = (Ereignisart.DOCH_ZWEI_BUECHER, Ereignisart.UMSTELLUNG_GEKLAERT)
# Art: Name des Felds im Stand und Name des Werts in `daten`
_FELDER = {
    Ereignisart.AUSGABE_BESTAETIGT: ("ausgabe", "ausgabe"),
    Ereignisart.ISBN_GESCANNT: ("isbn_gescannt", "isbn"),
    Ereignisart.STATUS_GEAENDERT: ("status", "status"),
    Ereignisart.STANDORT_GEAENDERT: ("standort", "standort"),
    Ereignisart.ANKAUF_GEMELDET: ("angenommen", "angenommen"),
    Ereignisart.PAKET_ZUGEORDNET: ("paket", "paket"),
}

_TEXT = (str, type(None))
_LISTE = (list,)
_JAHR = (int, type(None))
# Korrigierbare Felder und die erlaubten Typen ihres Werts, wie im Vertrag
_KORRIGIERBAR = {
    "titel": _TEXT, "originaltitel": _TEXT, "reihe": _TEXT, "band": _TEXT, "verlag": _TEXT,
    "auflage": _TEXT, "zustand": _TEXT, "widmung": _TEXT, "sprache": _TEXT,
    "originalsprache": _TEXT, "isbn": _TEXT, "autoren": _LISTE, "uebersetzer": _LISTE,
    "illustratoren": _LISTE, "erscheinungsjahr": _JAHR, "druckjahr": _JAHR,
    "signiert": (bool, type(None)),
}
# Was eine bestätigte Ausgabe setzt. Zustand, Signatur und Widmung gehören zum Exemplar.
_AUSGABE_FELDER = (
    "titel", "autoren", "uebersetzer", "illustratoren", "originaltitel", "originalsprache",
    "reihe", "band", "verlag", "auflage", "erscheinungsjahr", "druckjahr", "isbn", "sprache",
    "themen", "orte", "reihe_baende",
)


@dataclass(frozen=True)
class AppEreignis:
    """Wie eingegangen. Ob es brauchbar ist, prüft `je_exemplar`."""

    kennung: str
    geraet: str
    zeitpunkt: datetime
    art: str  # `Ereignisart`
    daten: Mapping
    empfangen: datetime | None = None  # beim Server, Spalte `ereignisse.empfangen`


@dataclass(frozen=True)
class Rahmen:
    """Wo ein Exemplar in einem Bild zu sehen ist, als Anteile 0 bis 1 von links oben."""

    exemplar: str
    x: float
    y: float
    breite: float
    hoehe: float


@dataclass(frozen=True)
class Zuordnung:
    je_exemplar: Mapping[str, tuple[Ereignis, ...]]  # für `korrekturen.aktueller_stand`
    offen: tuple[AppEreignis, ...]  # Ziel noch nicht (ganz) bekannt, jeden Lauf erneut
    abgelehnt: tuple[str, ...]  # Kennungen fehlerhafter Ereignisse, ohne ihren Inhalt


def je_exemplar(
    ereignisse: Iterable[AppEreignis],
    bilder: Mapping[str, Sequence[Rahmen]],
    ausgaben: Mapping[str, Mapping],
) -> Zuordnung:
    """Verteilt Ereignisse auf Exemplare.

    `bilder`: je Bildkennung die Rahmen aller dort bekannten Exemplare, auch der aus
    Nachbarfotos zusammengeführten. `ausgaben`: die Spalten der Ausgabe je Kennung.

    Offen bleiben ISBN-Scans ohne Exemplar und Vormerkungen zu Bildern, auf denen noch kein
    Buch bekannt ist. Trifft der Punkt kein Buch, sind alle des Bildes gesperrt und das
    Ereignis bleibt zugleich offen, weil ein Nachbarfoto das gemeinte noch liefern kann.
    """
    alle = list(ereignisse)
    brauchbar = [e for e in alle if _gueltig(e)]
    abgelehnt = {str(e.kennung) for e in alle if not _gueltig(e)} - {e.kennung for e in brauchbar}
    # Im Zweifel sperren: Eine fehlerhafte Vormerkung mit erkennbarem Ziel zählt trotzdem
    notfalls = [n for e in alle if not _gueltig(e) and (n := _notfalls(e))]
    je: dict[str, list[Ereignis]] = {}
    offen = []
    for e in einmalig(brauchbar + notfalls):
        ziele, bleibt_offen = _ziele(e, bilder)
        if bleibt_offen:
            offen.append(e)
        for exemplar, ausgabe in ziele:
            for feld, wert in _angaben(e, ausgabe, ausgaben):
                je.setdefault(exemplar, []).append(
                    Ereignis(e.kennung, e.geraet, e.zeitpunkt, feld, wert, e.empfangen)
                )
    return Zuordnung(
        {k: tuple(v) for k, v in je.items()}, tuple(offen), tuple(sorted(abgelehnt))
    )


def genannte_ausgaben(ereignisse: Iterable[AppEreignis]) -> set[str]:
    """Die Ausgaben, die Bestätigungen und Freigaben nennen: `je_exemplar` braucht ihre Spalten."""
    genannt = set()
    for e in filter(_gueltig, ereignisse):
        if e.art == Ereignisart.AUSGABE_BESTAETIGT:
            genannt.add(e.daten["ausgabe"])
        elif e.art == Ereignisart.FREIGEGEBEN:
            genannt |= {x["ausgabe"] for x in e.daten["exemplare"] if x["ausgabe"]}
    return genannt


def barcode_ereignis(
    kennung: str, geraet: str, zeitpunkt: datetime, barcode: str | None
) -> Ereignis | None:
    """Der Barcode einer Buchaufnahme zählt wie `isbn_gescannt` (contracts/).

    `barcode` aus der Abschlussdatei, `kennung` die des Bildes, `zeitpunkt` der Abschluss.
    Das Ergebnis kommt zu den Ereignissen des Exemplars. None: keine ISBN.
    """
    isbn = isbn13(barcode) if isinstance(barcode, str) else None
    return Ereignis(kennung, geraet, zeitpunkt, "isbn_gescannt", isbn) if isbn else None


def _ist_name(wert) -> bool:
    return isinstance(wert, str) and bool(wert)


def _mit_zone(wert) -> bool:
    return isinstance(wert, datetime) and wert.utcoffset() is not None


def _notfalls(e: AppEreignis) -> AppEreignis | None:
    """Eine fehlerhafte Vormerkung so ergänzt, dass sie sperren kann."""
    if e.art != Ereignisart.VORGEMERKT or not isinstance(e.daten, Mapping):
        return None
    ziel = e.daten.get("exemplar"), e.daten.get("bild")
    if not any(map(_ist_name, ziel)):
        return None
    if isinstance(e.zeitpunkt, datetime):
        zeitpunkt = e.zeitpunkt if _mit_zone(e.zeitpunkt) else e.zeitpunkt.replace(tzinfo=timezone.utc)
    else:
        # Ohne brauchbare Zeit: lieber jünger als jede Entscheidung
        zeitpunkt = (e.empfangen if _mit_zone(e.empfangen)
                     else datetime.max.replace(tzinfo=timezone.utc))
    return replace(
        e, kennung=str(e.kennung or f"fehlerhaft {ziel}"), geraet=str(e.geraet),
        zeitpunkt=zeitpunkt, empfangen=e.empfangen if _mit_zone(e.empfangen) else None,
    )


def _gueltig(e: AppEreignis) -> bool:
    if not (
        _ist_name(e.kennung) and _ist_name(e.geraet) and isinstance(e.daten, Mapping)
        and _mit_zone(e.zeitpunkt) and (e.empfangen is None or _mit_zone(e.empfangen))
        and e.art in tuple(Ereignisart)
    ):
        return False
    daten = e.daten
    if e.art in REGAL_ARTEN:
        return True  # was darin steht, prüft der Vertrag; `regalplan` rechnet damit
    if e.art == Ereignisart.DOCH_ZWEI_BUECHER:
        return _ist_name(daten.get("umstellung"))
    if e.art == Ereignisart.UMSTELLUNG_GEKLAERT:
        gemeint = daten.get("gemeint")
        return _ist_name(daten.get("frage")) and "gemeint" in daten and (
            gemeint is None or _ist_name(gemeint))
    if e.art == Ereignisart.FREIGEGEBEN:
        eintraege = daten.get("exemplare")
        return isinstance(eintraege, list) and all(
            isinstance(x, Mapping) and _ist_name(x.get("exemplar"))
            and "ausgabe" in x and isinstance(x["ausgabe"], _TEXT)
            for x in eintraege
        )
    if e.art == Ereignisart.VORGEMERKT:
        # Nichts weiter prüfen: Im Zweifel sperren
        return _ist_name(daten.get("exemplar")) or _ist_name(daten.get("bild"))
    if e.art == Ereignisart.ISBN_GESCANNT and "exemplar" not in daten:
        return _ist_name(daten.get("isbn")) and isinstance(daten.get("standort"), Mapping)
    if not _ist_name(daten.get("exemplar")):
        return False
    if e.art == Ereignisart.ANGABE_KORRIGIERT:
        feld, wert = daten.get("feld"), daten.get("wert")
        typen = _KORRIGIERBAR.get(feld) if isinstance(feld, str) else None
        if typen is None or "wert" not in daten or not isinstance(wert, typen):
            return False
        if isinstance(wert, list):
            return all(isinstance(x, str) for x in wert)
        return not (typen == _JAHR and isinstance(wert, bool))
    if e.art == Ereignisart.ENTSCHEIDUNG_BESONDERS:
        urteil, arten = daten.get("entscheidung"), daten.get("arten")
        if urteil not in tuple(Entscheidungsart):
            return False
        if arten is None:
            return urteil != Entscheidungsart.DOCH_VERKAUFEN
        return isinstance(arten, list) and all(isinstance(a, str) for a in arten)
    name = _FELDER[e.art][1]
    if name not in daten:
        return False
    wert = daten[name]
    if e.art == Ereignisart.STANDORT_GEAENDERT:
        return isinstance(wert, Mapping)
    if e.art == Ereignisart.ANKAUF_GEMELDET:
        return isinstance(wert, bool)
    if e.art == Ereignisart.PAKET_ZUGEORDNET:
        return isinstance(wert, _TEXT)
    # Welche Statuswechsel gehen, prüft `status.status_verlauf`
    return _ist_name(wert)


def _ziele(
    e: AppEreignis, bilder: Mapping[str, Sequence[Rahmen]]
) -> tuple[list[tuple[str, str | None]], bool]:
    """Betroffene Exemplare mit freigegebener Ausgabe, und ob das Ereignis offen bleibt."""
    daten = e.daten
    if e.art in REGAL_ARTEN or e.art in UMSTELL_ARTEN:
        return [], False
    if e.art == Ereignisart.FREIGEGEBEN:
        return [(x["exemplar"], x["ausgabe"]) for x in daten["exemplare"]], False
    if _ist_name(daten.get("exemplar")):
        return [(daten["exemplar"], None)], False
    if e.art != Ereignisart.VORGEMERKT:
        return [], True
    rahmen = bilder.get(daten["bild"], ())
    unsicher = not rahmen
    if daten.get("punkt") is not None:
        getroffen = _getroffen(rahmen, daten["punkt"])
        # Trifft der Punkt kein erkanntes Buch, lieber alle zurückhalten als keines
        unsicher = not getroffen
        rahmen = getroffen or rahmen
    return [(x, None) for x in sorted({r.exemplar for r in rahmen})], unsicher


def _getroffen(rahmen: Sequence[Rahmen], punkt) -> list[Rahmen]:
    try:
        x, y = punkt["x"], punkt["y"]
        return [r for r in rahmen if r.x <= x <= r.x + r.breite and r.y <= y <= r.y + r.hoehe]
    except (KeyError, TypeError):
        return []


def _angaben(
    e: AppEreignis, freigegebene: str | None, ausgaben: Mapping[str, Mapping]
) -> list[tuple[str, object]]:
    daten = e.daten
    if e.art == Ereignisart.FREIGEGEBEN:
        # Ohne Ausgabe heißt die Freigabe nur „gesehen“
        gesehen = [("freigegeben", True)]
        return gesehen + _ausgabe(freigegebene, ausgaben) if freigegebene else gesehen
    if e.art == Ereignisart.AUSGABE_BESTAETIGT:
        return _ausgabe(daten["ausgabe"], ausgaben)
    if e.art == Ereignisart.ANGABE_KORRIGIERT:
        return [(daten["feld"], _fest(daten["wert"]))]
    if e.art == Ereignisart.VORGEMERKT:
        art, grund = daten.get("art_des_werts"), daten.get("grund")
        return [("vorgemerkt", (art if isinstance(art, str) else None,
                                grund if isinstance(grund, str) else None))]
    if e.art == Ereignisart.ENTSCHEIDUNG_BESONDERS:
        return [("entscheidung", (daten["entscheidung"], _fest(daten.get("arten"))))]
    feld, name = _FELDER[e.art]
    return [(feld, _fest(daten[name]))]


def _ausgabe(kennung: str, ausgaben: Mapping[str, Mapping]) -> list[tuple[str, object]]:
    """Die Ausgabe selbst und alle ihre Angaben. Was sie nicht weiß, setzt nichts."""
    spalten = ausgaben.get(kennung, {})
    return [("ausgabe", kennung)] + [
        (feld, _fest(spalten[feld]))
        for feld in _AUSGABE_FELDER
        if spalten.get(feld) not in (None, "", [], ())
    ]


def _fest(wert):
    """Listen und Objekte aus JSON unveränderlich machen."""
    if isinstance(wert, list):
        return tuple(map(_fest, wert))
    if isinstance(wert, dict):
        return tuple(sorted((k, _fest(v)) for k, v in wert.items()))
    return wert
