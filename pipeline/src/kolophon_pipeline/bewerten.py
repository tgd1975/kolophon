"""Je Exemplar die Gründe, der Verkaufsweg und die Freigabe. Die Regeln stehen in core/.

Gefragt wird hier nichts; das macht der Schritt `einordnen`. Gerechnet wird aus den
gespeicherten Antworten und den bisherigen Zeilen in `besondere`: Ein Grund geht nie verloren.
"""
from collections.abc import Mapping
from dataclasses import replace

from kolophon_core.besondere import Grund
from kolophon_core.bewertung import bewerte_exemplar
from kolophon_core.hinweise import Einordnung, alle_gruende, vereinigt
from kolophon_core.isbn import isbn13
from kolophon_core.korrekturen import aktueller_stand
from kolophon_core.vertragsfelder import buch_aus_angaben
from kolophon_core.zweitexemplar import (
    Regalbuch, wartende_zweitexemplare, zweitexemplar_gruende,
)

from . import ids
from .auswerten import angaben_der_ki, geltende_isbn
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
    """`(eingabe, text)`. Die Eingabe beginnt mit dem Exemplar, damit sich auch die Antworten
    zu früheren Angaben finden: Ihre Gründe bleiben, auch wenn der Lauf danach abbrach."""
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
    eingaben = k.ki.eingaben(AUFGABE, _KOPF)
    angaben, einordnungen, ungueltig = {}, {}, set()
    for n, e in b.exemplare.items():
        eingabe, text = anfrage(e, k.konfig.ki["aufgaben"][AUFGABE])
        aktuell = k.ki.gespeichert(AUFGABE, eingabe)
        if aktuell is None and (nichts_zu_fragen(text, e) or e.ruecken_sha256 in k.ruecken_unlesbar
                                or k.ki.aufgegeben(AUFGABE, eingabe)):
            ungueltig.add(n)
        gilt = aktuell.zeile["ki_antwort"] if aktuell else None
        antworten = [a for eingabe in eingaben.get(_kopf(n), ()) for a in k.ki.alle(AUFGABE, eingabe)]
        einordnungen[n] = [
            Einordnung(a.zeile["ki_antwort"], e.zeit, a.daten["hinweise"],
                       gilt=a.zeile["ki_antwort"] == gilt)
            for a in antworten]
        angaben[n] = angaben_der_ki(
            e, aktuell.daten if aktuell else None,
            [a.daten for a in antworten if a.zeile["ki_antwort"] != gilt])
        e.buch = buch_aus_angaben(n, angaben[n], e.ereignisse)

    pruefungen = alle_gruende(
        [e.buch for e in b.exemplare.values()], einordnungen,
        {n: e.ereignisse for n, e in b.exemplare.items()}, k.konfig.besondere, k.konfig.schwellen,
        zeitpunkte={n: e.zeit for n, e in b.exemplare.items()}, bisher=_bisher(k),
        katalog_offen=b.katalog_offen(), nachfotos_offen=b.nachfotos_offen,
        foto_gescheitert=b.fotos_gescheitert, ungueltig=ungueltig)

    aufnahmen = {a["aufnahme"]: a["abgeschlossen"] for a in b.aufnahmen}

    def bewerte(n: str) -> None:
        e = b.exemplare[n]
        aufgenommen = [aufnahmen[a] for a in e.aufnahmen] + [b.abgelegt_um.get(n)]
        e.bewertung = bewerte_exemplar(
            e.buch, angaben[n], e.ereignisse, pruefungen[n], k.konfig.verkauf, k.konfig.schwellen,
            aufgenommen=max(filter(None, aufgenommen), default=None))
        e.stand = aktueller_stand(angaben[n], e.ereignisse)
        e.angaben, e.verlauf = e.bewertung.angaben, e.bewertung.verlauf

    for n in b.exemplare:
        bewerte(n)
    # Erst jetzt steht fest, welche Bücher gesperrt sind
    buecher = _regalbuecher(b, pruefungen)
    for n, gruende in zweitexemplar_gruende(buecher).items():
        pruefungen[n] = replace(pruefungen[n], gruende=vereinigt(pruefungen[n].gruende, gruende))
        bewerte(n)
        buecher[n] = replace(buecher[n], angaben=b.exemplare[n].angaben)
    for n in wartende_zweitexemplare(buecher):
        pruefungen[n] = replace(pruefungen[n], geprueft=False, hindernis=None)
        bewerte(n)


def _regalbuecher(b, pruefungen: Mapping) -> dict[str, Regalbuch]:
    buecher = {}
    angelegt = {n for ereignis, n in b.ortsscans.items() if n == neue_kennung(ereignis)}
    for n, e in b.exemplare.items():
        isbns = map(isbn13, (geltende_isbn(b, e), e.isbn_gescannt))
        ort = e.standort
        buecher[n] = Regalbuch(
            e.buch, frozenset(filter(None, isbns)), e.angaben, ort["kasten"], ort["boden"], e.zeit,
            pruefung_offen=not (pruefungen[n].geprueft or pruefungen[n].hindernis),
            # Vom Scan angelegte bleiben es, auch wenn jemand die ISBN später leert
            vom_scan=n in angelegt or e.isbn_gescannt is not None)
    return buecher


def _bisher(k: Kontext) -> dict[str, list[Grund]]:
    bisher: dict[str, list[Grund]] = {}
    for z in k.tabellen.lesen("besondere"):
        bisher.setdefault(z["exemplar"], []).append(Grund(
            z["art_des_werts"], z["zeitpunkt"], z["quelle"], z["ausloeser"], z["grund"],
            z["beleg"], z["sicherheit"]))
    return bisher
