"""Je Exemplar die Gründe, der Verkaufsweg und die Freigabe. Die Regeln stehen in core/.

Gefragt wird hier nichts; das macht der Schritt `einordnen`. Gerechnet wird aus den
gespeicherten Antworten und den bisherigen Zeilen in `besondere`: Ein Grund geht nie verloren.
"""
from kolophon_core.besondere import Grund
from kolophon_core.bewertung import bewerte_exemplar
from kolophon_core.hinweise import Einordnung, alle_gruende
from kolophon_core.korrekturen import aktueller_stand
from kolophon_core.vertragsfelder import buch_aus_angaben

from . import ids
from .auswerten import angaben_der_ki
from .exemplar import Exemplar
from .kontext import Kontext

AUFGABE = "buch_einordnen"
# Was das Modell über ein Buch erfährt; die Einordnung selbst gehört nicht dazu
_GEFRAGT = ("titel", "originaltitel", "autoren", "uebersetzer", "illustratoren", "verlag", "auflage",
            "erscheinungsjahr", "druckjahr", "sprache", "originalsprache", "reihe", "band", "themen",
            "orte")
_KOPF = 32  # Zeichen der Eingabe, die nur das Exemplar nennen


def _gekuerzt(wert):
    """Damit auch die längsten Angaben unter der Token-Grenze bleiben."""
    if isinstance(wert, (tuple, list)):
        return [_gekuerzt(x) for x in wert[:10]]
    return wert[:200] if isinstance(wert, str) else wert


def _kopf(exemplar: str) -> str:
    return ids.sha256(f"exemplar:{exemplar}")[:_KOPF]


def anfrage(e: Exemplar) -> tuple[str, str]:
    """`(eingabe, text)`. Die Eingabe beginnt mit dem Exemplar, damit sich auch die Antworten
    zu früheren Angaben finden: Ihre Gründe bleiben, auch wenn der Lauf danach abbrach."""
    text = ids.kanonisch({n: _gekuerzt(e.wert(n)) for n in _GEFRAGT
                          if e.wert(n) not in (None, "", (), [])})
    inhalt = ids.sha256(ids.kanonisch([text, e.ruecken_sha256]))[:64 - _KOPF]
    return _kopf(e.kennung) + inhalt, text


def bewerten(k: Kontext, b) -> None:
    """Setzt bei jedem Exemplar des Bestands `bewertung`, Stand, Angaben und Verlauf."""
    if k.zweck == "bibliothek":
        return
    eingaben = k.ki.eingaben(AUFGABE, _KOPF)
    angaben, einordnungen = {}, {}
    for n, e in b.exemplare.items():
        aktuell = k.ki.gespeichert(AUFGABE, anfrage(e)[0])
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
        katalog_offen=b.katalog_offen())

    for n, e in b.exemplare.items():
        e.bewertung = bewerte_exemplar(
            e.buch, angaben[n], e.ereignisse, pruefungen[n], k.konfig.verkauf, k.konfig.schwellen)
        e.stand = aktueller_stand(angaben[n], e.ereignisse)
        e.angaben, e.verlauf = e.bewertung.angaben, e.bewertung.verlauf


def _bisher(k: Kontext) -> dict[str, list[Grund]]:
    bisher: dict[str, list[Grund]] = {}
    for z in k.tabellen.lesen("besondere"):
        bisher.setdefault(z["exemplar"], []).append(Grund(
            z["art_des_werts"], z["zeitpunkt"], z["quelle"], z["ausloeser"], z["grund"],
            z["beleg"], z["sicherheit"]))
    return bisher
