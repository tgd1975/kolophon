"""Die Dateien des Servers lesen und prüfen. Protokolliert werden Namen, nie Inhalte."""
import json
import logging

import kolophon_contracts as vertrag
from kolophon_core.isbn import isbn13

from .. import zeit
from ..kontext import Kontext

protokoll = logging.getLogger("kolophon_pipeline")


def _json(inhalt: bytes | None):
    try:
        return json.loads(inhalt or b"")
    except (ValueError, RecursionError):
        return None


def abschluss_gueltig(daten, sammlung: str, name: str) -> bool:
    if not vertrag.ist_gueltig("ablage/abschluss", daten):
        return False
    bilder = daten["bilder"]
    try:
        for wert in (daten["begonnen"], daten["abgeschlossen"], *(b["aufgenommen"] for b in bilder)):
            zeit.lesen(wert)
    except ValueError:
        return False
    return (
        name == f"{daten['aufnahme']}.json"
        and daten["sammlung"] == sammlung
        and daten["anzahl"] == len(bilder)
        and len({b["bild"] for b in bilder}) == len(bilder)
        and all(b["datei"].startswith(f"bilder/{b['sha256']}.") for b in bilder)
    )


def ereignis_gueltig(daten, sammlung: str, name: str) -> bool:
    if not vertrag.ist_gueltig("ablage/ereignis", daten):
        return False
    ereignis = daten["ereignis"]
    try:
        zeit.lesen(daten["empfangen"])
        zeit.lesen(ereignis["zeitpunkt"])
    except ValueError:
        return False
    inhalt = ereignis["daten"]
    wert = inhalt.get("wert") if inhalt.get("feld") == "isbn" else inhalt.get("isbn")
    return (
        name == f"{ereignis['kennung']}.json"
        and ereignis["sammlung"] == sammlung
        and (wert is None or isbn13(wert) == wert)  # Die Prüfziffer kennt das Schema nicht
    )


def abschluesse(k: Kontext) -> list[dict]:
    """Die brauchbaren Abschlussdateien. Unbrauchbare wandern nach abgelegt/.

    Je Lauf einmal gelesen: Was danach eintrifft, holt der nächste Lauf, für alle Schritte gleich.
    """
    if k.abschluesse is not None:
        return k.abschluesse
    ergebnis = k.abschluesse = []
    for name in k.ablage.dateien(k.sammlung, "eingang"):
        daten = _json(k.lies(f"eingang/{name}"))
        if abschluss_gueltig(daten, k.sammlung, name):
            ergebnis.append(daten)
        else:
            protokoll.warning("Aufnahme %s ist unbrauchbar und wird abgelegt", name)
            k.ablage.ablegen(k.sammlung, "eingang", name)
    return ergebnis


def ereignisdateien(k: Kontext) -> list[dict]:
    ergebnis = []
    for name in k.ablage.dateien(k.sammlung, "ereignisse"):
        daten = _json(k.lies(f"ereignisse/{name}"))
        if ereignis_gueltig(daten, k.sammlung, name):
            ergebnis.append(daten)
        else:
            protokoll.warning("Ereignis %s ist unbrauchbar und wird abgelegt", name)
            k.ablage.ablegen(k.sammlung, "ereignisse", name)
    return ergebnis


def _abgelegte(k: Kontext):
    """Je abgelegter Aufnahme ihr Inhalt, soweit er noch eine Kennung und Bilder nennt."""
    for name in k.ablage.dateien(k.sammlung, "abgelegt"):
        daten = _json(k.lies(f"abgelegt/{name}"))
        if (isinstance(daten, dict) and isinstance(daten.get("bilder"), list)
                and vertrag.ist_gueltig("gemeinsam/Uuid", daten.get("aufnahme"))):
            yield daten


def _abschluss_um(daten: dict):
    try:
        return zeit.lesen(daten["abgeschlossen"])
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def abgelegte_aufnahmen(k: Kontext) -> list[tuple[str, list[str], object]]:
    """Je abgelegter Aufnahme Kennung, Bilder und Abschlusszeit, soweit die Datei sie noch nennt."""
    return [
        (daten["aufnahme"],
         [b["bild"] for b in daten["bilder"]
          if isinstance(b, dict) and vertrag.ist_gueltig("gemeinsam/Uuid", b.get("bild"))],
         _abschluss_um(daten) or k.uhr())  # Nur für die Reihenfolge; die Meldung ändert sich dadurch nicht
        for daten in _abgelegte(k)
    ]


def abgelegte_nachfotos(k: Kontext) -> list[tuple[str, str, object]]:
    """Je abgelegter Aufnahme eines erfassten Buchs Kennung, Exemplar und Abschlusszeit oder None."""
    return [
        (daten["aufnahme"], daten["exemplar"], _abschluss_um(daten)) for daten in _abgelegte(k)
        if vertrag.ist_gueltig("gemeinsam/Uuid", daten.get("exemplar"))
    ]
