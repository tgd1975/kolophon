"""Verkaufsweg je Buch, seitenweise. `ab` merkt sich, wo die vorige Seite endete."""
import base64
import json
import re

from .. import eingabe
from ..dienste import Dienste
from ..fehler import Fehler
from ..tabellen import lesen
from . import ausstehend, leere_zuerst, standort

_AB = re.compile(r"[A-Za-z0-9_-]{1,200}")
_FELDER = ("kasten", "boden", "reihe", "position", "exemplar")
_TYPEN = ((str,), (str, type(None)), (int, type(None)), (int, type(None)), (str,))


def _schluessel(werte) -> tuple:
    return leere_zuerst(*werte)


def _schreibe_ab(zeile: dict) -> str:
    text = json.dumps([zeile[f] for f in _FELDER], separators=(",", ":"))
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def lies_ab(ab: str) -> list:
    ungueltig = Fehler("anfrage_ungueltig", feld="ab")
    if not _AB.fullmatch(ab):
        raise ungueltig
    try:
        werte = json.loads(base64.urlsafe_b64decode(ab + "=" * (-len(ab) % 4)).decode())
    except (ValueError, RecursionError):
        raise ungueltig from None
    if not (isinstance(werte, list) and len(werte) == len(_TYPEN)
            and all(type(w) in t for w, t in zip(werte, _TYPEN))
            and eingabe.UUID.fullmatch(werte[-1])):
        raise ungueltig
    return werte


def antwort(dienste: Dienste, sammlung: str, ab: str | None, limit: int) -> dict:
    nach = None if ab is None else _schluessel(lies_ab(ab))
    stand = dienste.ablage.stand(sammlung)["stand"]
    if stand is None:
        return {"stand": None, "eintraege": [], "weiter": None}
    offen = ausstehend.lies(dienste, sammlung)
    zeilen = [z for z in lesen.verkauf(dienste.tabellen, sammlung) if not offen.betrifft(z)]
    zeilen.sort(key=lambda z: _schluessel(z[f] for f in _FELDER))
    if nach is not None:
        zeilen = [z for z in zeilen if _schluessel(z[f] for f in _FELDER) > nach]
    seite = zeilen[:limit]
    return {"stand": stand, "eintraege": [_eintrag(z) for z in seite],
            "weiter": _schreibe_ab(seite[-1]) if len(zeilen) > limit else None}


def _eintrag(z: dict) -> dict:
    # Nur ein ausdrückliches False ist frei
    zurueckgehalten = z["zurueckgehalten"] is not False
    return {
        "exemplar": z["exemplar"], "standort": standort(z), "titel": z["titel"],
        "autoren": z["autoren"], "ruecken_bild": z["ruecken_sha256"],
        "weg": None if zurueckgehalten else z["weg"], "hinweis": z["hinweis"],
        "begruendung": z["begruendung"], "zurueckgehalten": zurueckgehalten,
        "isbn": z["isbn"], "isbn_aus_scan": z["isbn_aus_scan"], "status": z["status"],
    }
