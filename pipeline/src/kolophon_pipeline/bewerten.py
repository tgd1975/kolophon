"""Je Exemplar die Gründe, der Verkaufsweg und die Freigabe. Die Regeln stehen in core/.

Gefragt wird hier nichts; das macht der Schritt `einordnen`. Gründe kommen nur von Menschen: aus
den Vormerkungen und aus den bisherigen Zeilen in `besondere`. Keiner davon geht verloren.
"""
from collections.abc import Mapping
from dataclasses import replace

from kolophon_core.besondere import Grund
from kolophon_core.bewertung import bewerte_exemplar
from kolophon_core.hinweise import alle_gruende, vereinigt
from kolophon_core.isbn import isbn13
from kolophon_core.korrekturen import aktueller_stand
from kolophon_core.vertragsfelder import buch_aus_angaben
from kolophon_core.zweitexemplar import (
    Regalbuch, nur_von_menschen, wartende_zweitexemplare, zweitexemplar_gruende,
)

from . import ids
from .auswerten import angaben_der_ki, geltende_isbn, verworfene_isbn
from .exemplar import Exemplar
from .kontext import Kontext
from .scanzuordnung import neue_kennung

AUFGABE = "buch_einordnen"
# Was das Modell über ein Buch erfährt; die Einordnung selbst gehört nicht dazu. Passt nicht alles
# in den Text, gehen die vorderen vor.
_GEFRAGT = ("titel", "autoren", "erscheinungsjahr", "druckjahr", "sprache", "originalsprache",
            "verlag", "reihe", "band", "auflage", "originaltitel", "themen", "orte", "uebersetzer",
            "illustratoren")
_KOPF = 32  # Zeichen der Eingabe, die nur das Exemplar nennen


def _gekuerzt(wert, grenzen: Mapping):
    zeichen = grenzen["zeichen_je_angabe_hoechstens"]
    if isinstance(wert, (tuple, list)):
        return [x[:zeichen] for x in wert[:grenzen["eintraege_je_liste_hoechstens"]]]
    return wert[:zeichen] if isinstance(wert, str) else wert


def _angaben(e: Exemplar, grenzen: Mapping) -> str:
    """Der Text an das Modell, damit auch die längsten Angaben unter der Token-Grenze bleiben.

    `grenzen`: `aufgaben.buch_einordnen` aus config/ki.toml.
    """
    angaben = {}
    for n in _GEFRAGT:
        if (wert := e.wert(n)) in (None, "", (), []):
            continue
        versuch = angaben | {n: _gekuerzt(wert, grenzen)}
        if len(ids.kanonisch(versuch)) <= grenzen["text_zeichen_hoechstens"]:
            angaben = versuch
    return ids.kanonisch(angaben)


def _kopf(exemplar: str) -> str:
    return ids.sha256(f"exemplar:{exemplar}")[:_KOPF]


def anfrage(e: Exemplar, grenzen: Mapping) -> tuple[str, str]:
    """`(eingabe, text)`. Die Eingabe beginnt mit dem Exemplar. Diese Form bleibt, sonst fänden
    sich die gespeicherten Antworten nicht wieder."""
    text = _angaben(e, grenzen)
    inhalt = ids.sha256(ids.kanonisch([text, e.ruecken_sha256]))[:64 - _KOPF]
    return _kopf(e.kennung) + inhalt, text


def nichts_zu_fragen(text: str, e: Exemplar) -> bool:
    """Ohne Angaben und ohne Rückenbild fragt niemand: Auf eine Antwort ist nicht zu warten."""
    return text == "{}" and not e.ruecken_sha256


def bewerten(k: Kontext, b) -> None:
    """Setzt bei jedem Exemplar des Bestands `bewertung`, Stand, Angaben und Verlauf."""
    if k.zweck == "bibliothek":
        return
    angaben, eingeordnet, ungueltig = {}, set(), set()
    for n, e in b.exemplare.items():
        eingabe, text = anfrage(e, k.konfig.ki["aufgaben"][AUFGABE])
        aktuell = k.ki.gespeichert(AUFGABE, eingabe)
        if aktuell is None and (nichts_zu_fragen(text, e) or e.ruecken_sha256 in k.ruecken_unlesbar
                                or k.ki.aufgegeben(AUFGABE, eingabe)):
            ungueltig.add(n)
        if aktuell:
            eingeordnet.add(n)
        angaben[n] = angaben_der_ki(e, aktuell.daten if aktuell else None)
        e.buch = buch_aus_angaben(n, angaben[n], e.ereignisse)

    pruefungen = alle_gruende(
        [e.buch for e in b.exemplare.values()],
        {n: e.ereignisse for n, e in b.exemplare.items()}, bisher=von_menschen(k),
        katalog_offen=b.katalog_offen(), nachfotos_offen=b.nachfotos_offen,
        foto_gescheitert=b.fotos_gescheitert, eingeordnet=eingeordnet, ungueltig=ungueltig)

    aufnahmen = {a["aufnahme"]: a["abgeschlossen"] for a in b.aufnahmen}

    def bewerte(n: str) -> None:
        e = b.exemplare[n]
        aufgenommen = [aufnahmen[a] for a in e.aufnahmen] + [b.abgelegt_um.get(n)]
        e.bewertung = bewerte_exemplar(
            e.buch, angaben[n], e.ereignisse, pruefungen[n], k.konfig.verkauf, k.konfig.schwellen,
            aufgenommen=max(filter(None, aufgenommen), default=None),
            offene=e.offene, zurueckgestellt=e.zurueckgestellt)
        e.stand = aktueller_stand(angaben[n], e.ereignisse)
        e.angaben, e.verlauf = e.bewertung.angaben, e.bewertung.verlauf

    for n in b.exemplare:
        bewerte(n)
    # Erst jetzt steht fest, welche Bücher gesperrt sind
    buecher = _regalbuecher(b, pruefungen)
    gleich = b.umstellung.gleich()
    for n, gruende in zweitexemplar_gruende(buecher, gleich, b.umstellung.getrennt()).items():
        pruefungen[n] = replace(pruefungen[n], gruende=vereinigt(pruefungen[n].gruende, gruende))
        bewerte(n)
        buecher[n] = replace(buecher[n], angaben=b.exemplare[n].angaben)
    for n in wartende_zweitexemplare(buecher, gleich):
        pruefungen[n] = replace(pruefungen[n], geprueft=False, hindernis=None)
        bewerte(n)


def _regalbuecher(b, pruefungen: Mapping) -> dict[str, Regalbuch]:
    buecher = {}
    angelegt = {n for ereignis, n in b.ortsscans.items() if n == neue_kennung(ereignis)}
    for n, e in b.exemplare.items():
        isbns = map(isbn13, (geltende_isbn(b, e), e.isbn_gescannt, verworfene_isbn(e)))
        ort = e.standort
        buecher[n] = Regalbuch(
            e.buch, frozenset(filter(None, isbns)), e.angaben, ort["kasten"], ort["boden"], e.zeit,
            pruefung_offen=not (pruefungen[n].geprueft or pruefungen[n].hindernis),
            # Vom Scan angelegte bleiben es, auch wenn jemand die ISBN später leert
            vom_scan=n in angelegt or e.isbn_gescannt is not None)
    return buecher


def von_menschen(k: Kontext) -> dict[str, tuple[Grund, ...]]:
    """Die Gründe, die schon in `besondere` stehen und bleiben, je Exemplar."""
    bisher: dict[str, list[Grund]] = {}
    for z in k.tabellen.lesen("besondere"):
        bisher.setdefault(z["exemplar"], []).append(Grund(
            z["art_des_werts"], z["zeitpunkt"], z["quelle"], z["ausloeser"], z["grund"],
            z["beleg"], z["sicherheit"]))
    return nur_von_menschen(bisher)
