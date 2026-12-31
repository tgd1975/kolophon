"""Welche Bände ein Titel und eine Ausgabe nennen, und ob sie sich widersprechen.

Eine Ausgabe ist, was ein Katalog liefert: `titel`, `reihe`, `band` (die Nummer in der Reihe) und,
wenn er sie nennt, `bandzaehlung` und `teiltitel` eines mehrbändigen Werks.
"""
import re
from collections.abc import Mapping

from .titelteile import (
    BANDANGABE, ORDNUNG, ORDNUNGSWOERTER, RAND, ROEMISCH, ROEMISCHE_ZIFFERN, geordnet, zerlegt,
)
from .vergleich import vergleichsform

_ZIFFERN = r"(?<!\w)\d{1,3}(?!\w)"
_ARABISCH = rf"(?P<von>{_ZIFFERN}) ?[-–] ?(?P<bis>{_ZIFFERN})|(?P<zahl>{_ZIFFERN})"
# In einer Bandangabe oder Bandzählung zählt jede Art von Zahl, sonst nur Ziffern
_IN_ANGABE = re.compile(rf"{_ARABISCH}|\b(?P<wort>{ROEMISCH}|{ORDNUNG})\b", re.IGNORECASE)
_IN_ZIFFERN = re.compile(_ARABISCH)
_JAHRE = re.compile(r"\d{4}(?: ?[-–/] ?\d{2,4})?")
# Eine römische Zahl ohne „Band“ nur groß und nur, wo sie allein oder vorne mit Punkt steht
_ROEMISCH_VORNE = re.compile(rf"(?P<wort>{ROEMISCH.upper()})(?:\.|$)")
_NACHGESTELLT = re.compile(rf" (?:(?P<zahl>\d{{1,3}})|(?P<wort>{ROEMISCH.upper()}))$")
# So verzeichnet die BnF: „Titre. 2, Sous-titre“
_MITTEN = re.compile(rf"\. (?:(?P<zahl>\d{{1,3}})|(?P<wort>{ROEMISCH.upper()})), ")


def _zahl(wort: str) -> int | None:
    """Eine römische Zahl oder ein Ordnungswort."""
    wort = wort.casefold()
    if (nummer := ORDNUNGSWOERTER.get(re.sub(r"e[rsnm]?$", "", wort))) is not None:
        return nummer
    # Ohne Beachtung der Schreibweise passt auch „ı“ auf „i“
    if not set(wort) <= ROEMISCHE_ZIFFERN.keys():
        return None
    werte = [ROEMISCHE_ZIFFERN[z] for z in wort]
    return sum(-w if w < max(werte[i:]) else w for i, w in enumerate(werte))


def _aus(treffer: re.Match) -> set[int]:
    teile = treffer.groupdict()
    if teile.get("von"):
        von, bis = int(teile["von"]), int(teile["bis"])
        return set(range(von, bis + 1)) or {von, bis}
    if teile.get("zahl"):
        return {int(teile["zahl"])}
    return {_zahl(teile["wort"])} - {None}


def _zahlen(text: str, muster: re.Pattern = _IN_ANGABE) -> set[int]:
    return set().union(*(_aus(t) for t in muster.finditer(text)))


def _beilaeufig(teil: str) -> set[int]:
    """Die Zahlen in einem weggelassenen Teil: „2“, „II“, „Band II“. Jahreszahlen nicht."""
    teil = _JAHRE.sub(" ", teil).strip(RAND.replace(".", ""))
    zahlen = _zahlen(teil, _IN_ZIFFERN).union(*(_zahlen(t[0]) for t in BANDANGABE.finditer(teil)))
    vorne = _ROEMISCH_VORNE.match(teil)
    return zahlen | (_aus(vorne) if vorne else set())


def bandnummern(titel: str | None) -> set[int]:
    """Jede Nummer, die ein Titel als Band meinen kann."""
    teile = zerlegt(titel)
    zahlen = set().union(*(_zahlen(a) for a in teile.bandangaben), *map(_beilaeufig, teile.weg))
    if teile.kurz and (ende := _NACHGESTELLT.search(teile.kurz)):
        zahlen |= _aus(ende)
    return zahlen | _zahlen(geordnet(titel), _MITTEN)


def werkform(titel: str | None) -> str:
    return vergleichsform(zerlegt(titel).kurz or "")


def ausgabe_baende(ausgabe: Mapping, gelesen: str | None) -> set[int]:
    """Die Bandnummern einer Ausgabe. Die Nummer in der Reihe zählt nur, wenn die Reihe wie das
    gelesene Werk heißt: Sonst ist es die einer Verlagsreihe."""
    zaehlung = list(ausgabe.get("bandzaehlung", ()))
    reihe, nummer = ausgabe.get("reihe"), ausgabe.get("band")
    if reihe and nummer and vergleichsform(reihe) == werkform(gelesen):
        zaehlung.append(nummer)
    return bandnummern(ausgabe.get("titel")).union(*map(_zahlen, zaehlung))


def anderer_band(gelesen: str | None, ausgabe: Mapping) -> bool:
    """Nennen Gelesenes und Ausgabe je eine Bandnummer, aber keine gemeinsame?

    Nennt eine Seite keine, ist es kein Widerspruch.
    """
    eine, andere = bandnummern(gelesen), ausgabe_baende(ausgabe, gelesen)
    return bool(eine and andere and not eine & andere)
