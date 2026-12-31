"""Ereignisse aus der App (contracts/ereignisse) als Angaben je Exemplar."""
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from .korrekturen import Ereignis, einmalig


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


# Art: Name des Felds im Stand und Name des Werts in `daten`
_FELDER = {
    Ereignisart.AUSGABE_BESTAETIGT: ("ausgabe", "ausgabe"),
    Ereignisart.ISBN_GESCANNT: ("isbn_gescannt", "isbn"),
    Ereignisart.ENTSCHEIDUNG_BESONDERS: ("entscheidung", "entscheidung"),
    Ereignisart.STATUS_GEAENDERT: ("status", "status"),
    Ereignisart.STANDORT_GEAENDERT: ("standort", "standort"),
    Ereignisart.ANKAUF_GEMELDET: ("angenommen", "angenommen"),
    Ereignisart.PAKET_ZUGEORDNET: ("paket", "paket"),
}


@dataclass(frozen=True)
class AppEreignis:
    kennung: str
    geraet: str
    zeitpunkt: datetime
    art: Ereignisart
    daten: Mapping

    def __post_init__(self):
        object.__setattr__(self, "art", Ereignisart(self.art))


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
    offen: tuple[AppEreignis, ...]  # Ziel noch unbekannt, beim nächsten Lauf erneut versuchen


def je_exemplar(
    ereignisse: Iterable[AppEreignis], bilder: Mapping[str, Sequence[Rahmen]]
) -> Zuordnung:
    """Verteilt Ereignisse auf Exemplare. `bilder`: Rahmen je Bildkennung.

    Offen bleiben Vormerkungen zu noch nicht gelesenen Bildern und ISBN-Scans ohne
    Exemplar, denn zuordnen oder anlegen kann sie nur die Pipeline.
    """
    je: dict[str, list[Ereignis]] = {}
    offen = []
    for e in einmalig(ereignisse):
        ziele = _ziele(e, bilder)
        # Eine Freigabe ohne Exemplare ist erledigt, kein unbekanntes Ziel
        if not ziele and e.art != Ereignisart.FREIGEGEBEN:
            offen.append(e)
            continue
        feld, wert = _angabe(e)
        for exemplar in ziele:
            je.setdefault(exemplar, []).append(
                Ereignis(e.kennung, e.geraet, e.zeitpunkt, feld, wert)
            )
    return Zuordnung({k: tuple(v) for k, v in je.items()}, tuple(offen))


def _ziele(e: AppEreignis, bilder: Mapping[str, Sequence[Rahmen]]) -> list[str]:
    daten = e.daten
    if e.art == Ereignisart.FREIGEGEBEN:
        return list(daten["exemplare"])
    if daten.get("exemplar"):
        return [daten["exemplar"]]
    if e.art != Ereignisart.VORGEMERKT:
        return []
    rahmen = bilder.get(daten["bild"], ())
    if punkt := daten.get("punkt"):
        getroffen = [
            r for r in rahmen
            if r.x <= punkt["x"] <= r.x + r.breite and r.y <= punkt["y"] <= r.y + r.hoehe
        ]
        # Trifft der Punkt kein erkanntes Buch, lieber alle zurückhalten als keines
        rahmen = getroffen or rahmen
    return sorted({r.exemplar for r in rahmen})


def _angabe(e: AppEreignis) -> tuple[str, object]:
    daten = e.daten
    if e.art == Ereignisart.ANGABE_KORRIGIERT:
        return daten["feld"], _fest(daten["wert"])
    if e.art == Ereignisart.FREIGEGEBEN:
        return "freigegeben", True
    if e.art == Ereignisart.VORGEMERKT:
        return "vorgemerkt", (daten.get("art_des_werts"), daten.get("grund"))
    feld, name = _FELDER[e.art]
    return feld, _fest(daten[name])


def _fest(wert):
    """Listen und Objekte aus JSON unveränderlich machen."""
    if isinstance(wert, list):
        return tuple(map(_fest, wert))
    if isinstance(wert, dict):
        return tuple(sorted((k, _fest(v)) for k, v in wert.items()))
    return wert
