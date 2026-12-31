"""Die Dateien des Servers lesen und prüfen. Protokolliert werden Namen, nie Inhalte."""
import json
import logging

import kolophon_contracts as vertrag
from kolophon_core.isbn import isbn13

from .. import ids, zeit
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
            if kennung := _kennung(name):
                _vermerke_ablegen(k, kennung)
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


_VERMERK = "aufnahme-"


def _kennung(name: str) -> str | None:
    """Die Kennung am Ende eines Dateinamens: Der Server benennt jede Datei nach ihr."""
    kennung = name.removesuffix(".json")[-36:]
    return kennung if vertrag.ist_gueltig("gemeinsam/Uuid", kennung) else None


def _vermerke_ablegen(k: Kontext, kennung: str):
    """Dass eine Aufnahme abgelegt ist und seit wann. In abgelegt/ liegen auch Ereignisse, und
    nicht jede Datei nennt noch eine Zeit."""
    um = k.uhr()
    k.ablage.speichern(
        k.sammlung, f"abgelegt/{_VERMERK}{kennung}.json",
        ids.kanonisch({"abgelegt": zeit.schreiben(um)}).encode(), ueberschreiben=True)
    return um


def _abgelegte_dateien(k: Kontext):
    """Je Datei in abgelegt/ ihr Name und ihr Inhalt, soweit er ein Objekt ist."""
    for name in k.ablage.dateien(k.sammlung, "abgelegt"):
        daten = _json(k.lies(f"abgelegt/{name}"))
        yield name, daten if isinstance(daten, dict) else {}


def _abgelegte(k: Kontext):
    """Je abgelegter Aufnahme ihr Inhalt, soweit er noch eine Kennung und Bilder nennt."""
    for _, daten in _abgelegte_dateien(k):
        if (isinstance(daten.get("bilder"), list)
                and vertrag.ist_gueltig("gemeinsam/Uuid", daten.get("aufnahme"))):
            yield daten


def _zeit(wert):
    try:
        return zeit.lesen(wert)
    except (TypeError, ValueError, AttributeError):
        return None


def _abschluss_um(daten: dict):
    return _zeit(daten.get("abgeschlossen"))


def _aufnahme_um(daten: dict):
    """Der Abschluss, sonst die späteste Zeit, die die Datei sonst noch nennt."""
    if um := _abschluss_um(daten):
        return um
    bilder = daten.get("bilder") if isinstance(daten.get("bilder"), list) else []
    zeiten = [daten.get("begonnen"), *(b.get("aufgenommen") for b in bilder if isinstance(b, dict))]
    return max(filter(None, map(_zeit, zeiten)), default=None)


def abgelegte_aufnahmen(k: Kontext) -> list[tuple[str, list[str], object]]:
    """Je abgelegter Aufnahme Kennung, Bilder und Abschlusszeit, soweit die Datei sie noch nennt."""
    return [
        (daten["aufnahme"],
         [b["bild"] for b in daten["bilder"]
          if isinstance(b, dict) and vertrag.ist_gueltig("gemeinsam/Uuid", b.get("bild"))],
         _abschluss_um(daten) or k.uhr())  # Nur für die Reihenfolge; die Meldung ändert sich dadurch nicht
        for daten in _abgelegte(k)
    ]


def abgelegte_nachfotos(k: Kontext) -> list[tuple[str, str | None, object]]:
    """Je abgelegter Aufnahme Kennung, Exemplar und Zeit. Ohne Exemplar: Die Datei nennt keines
    mehr. Ohne jede lesbare Zeit zählt, wann sie abgelegt wurde; hat das niemand vermerkt, holt
    dieser Lauf es nach: Mit der Uhr jedes Laufs wäre keine Entscheidung je jünger."""
    nachfotos, vermerkt = {}, {}
    for name, daten in _abgelegte_dateien(k):
        if not (kennung := _kennung(name)):
            continue
        if name.startswith(_VERMERK):
            vermerkt[kennung] = _zeit(daten.get("abgelegt"))
        elif vertrag.ist_gueltig("gemeinsam/Uuid", daten.get("exemplar")):
            nachfotos[kennung] = (daten["exemplar"], _aufnahme_um(daten))
    return [
        (kennung, exemplar, um or vermerkt.get(kennung) or _vermerke_ablegen(k, kennung))
        for kennung, (exemplar, um) in nachfotos.items()
    ] + [(kennung, None, um) for kennung, um in vermerkt.items() if kennung not in nachfotos]
