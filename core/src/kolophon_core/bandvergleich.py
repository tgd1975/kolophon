"""Welche Bände ein Titel und eine Ausgabe nennen, und ob sie sich widersprechen.

Eine Ausgabe ist, was ein Katalog liefert: `titel`, `reihe`, `band` (die Nummer in der Reihe) und,
wenn er sie nennt, `bandzaehlung` und `teiltitel` eines mehrbändigen Werks.

Ausdrücklich genannt ist ein Band mit Wort („2. Teil“), als Bandzählung, in der Form der BnF oder
als Nummer der gleichnamigen Reihe. Nennen beide Seiten so einen, zählen nur diese. Sonst zählt jede
Zahl, die ein Band sein kann.
"""
import re
from collections.abc import Mapping
from typing import NamedTuple

from .titelteile import (
    BANDANGABE, ORDNUNG, ORDNUNGSWOERTER, RAND, ROEMISCH, ROEMISCHE_ZIFFERN, geordnet, zerlegt,
)
from .vergleich import vergleichsform

_ZIFFERN = r"(?<!\w)\d{1,3}(?!\w)"
_ARABISCH = rf"(?P<von>{_ZIFFERN}) ?[-–] ?(?P<bis>{_ZIFFERN})|(?P<zahl>{_ZIFFERN})"
# In einer Bandangabe oder Bandzählung zählt jede Art von Zahl, sonst nur Ziffern
_IN_ANGABE = re.compile(rf"{_ARABISCH}|\b(?P<wort>{ROEMISCH}|{ORDNUNG})\b", re.IGNORECASE)
_IN_ZIFFERN = re.compile(_ARABISCH)
_JAHRE = re.compile(r"(?<!\d)\d{4}(?: ?[-–/] ?\d{2,4})?(?!\d)")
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


class _Baende(NamedTuple):
    ausdruecklich: set[int]
    alle: set[int]


def _im_titel(titel: str | None) -> _Baende:
    ganz = geordnet(titel)
    ausdruecklich = _zahlen(ganz, _MITTEN).union(*(_zahlen(t[0]) for t in BANDANGABE.finditer(ganz)))
    teile = zerlegt(titel)
    alle = ausdruecklich.union(*(_zahlen(a) for a in teile.bandangaben), *map(_beilaeufig, teile.weg))
    if teile.kurz and (ende := _NACHGESTELLT.search(teile.kurz)):
        alle |= _aus(ende)
    return _Baende(ausdruecklich, alle)


def bandnummern(titel: str | None) -> set[int]:
    """Jede Nummer, die ein Titel als Band meinen kann."""
    return _im_titel(titel).alle


def _werkform(titel: str | None) -> str:
    return vergleichsform(zerlegt(titel).kurz or "")


def _der_ausgabe(ausgabe: Mapping, gelesen: str | None) -> _Baende:
    """Die Nummer in der Reihe zählt nur, wenn die Reihe wie das gelesene Werk heißt: Sonst ist es
    die einer Verlagsreihe."""
    zaehlung = list(ausgabe.get("bandzaehlung", ()))
    reihe, nummer = ausgabe.get("reihe"), ausgabe.get("band")
    if reihe and nummer and vergleichsform(reihe) == _werkform(gelesen):
        zaehlung.append(nummer)
    gezaehlt = set().union(*map(_zahlen, zaehlung))
    titel = _im_titel(ausgabe.get("titel"))
    return _Baende(titel.ausdruecklich | gezaehlt, titel.alle | gezaehlt)


def _verglichen(eine: _Baende, andere: _Baende) -> tuple[set[int], set[int]]:
    if eine.ausdruecklich and andere.ausdruecklich:
        return eine.ausdruecklich, andere.ausdruecklich
    return eine.alle, andere.alle


def anderer_band(gelesen: str | None, ausgabe: Mapping) -> bool:
    """Nennen Gelesenes und Ausgabe je eine Bandnummer, aber keine gemeinsame?

    Nennt eine Seite keine, ist es kein Widerspruch.
    """
    eine, andere = _verglichen(_im_titel(gelesen), _der_ausgabe(ausgabe, gelesen))
    return bool(eine and andere and not eine & andere)


def gleicher_band(eine: Mapping, andere: Mapping, gelesen: str | None) -> bool:
    """Nennen zwei Ausgaben dieselben Nummern, auch beide keine?"""
    x, y = _verglichen(_der_ausgabe(eine, gelesen), _der_ausgabe(andere, gelesen))
    return x == y
