"""Lockerere Fassungen einer Katalogsuche, für den Fall, dass die genaue nichts findet.

Aus dem Gelesenen wird nur weggelassen, nie etwas ergänzt oder geraten.
"""
import re
from collections.abc import Collection
from typing import NamedTuple

from .titelteile import RAND, geordnet, lesbare_teile, ohne_klammern, zerlegt
from .vergleich import vergleichsform

_HERAUSGEBER = re.compile(
    r"(?:\bherausgegeben\b|\bherausgeber(?:in(?:nen)?)?\b|\bhrsg\b|\bhgg?\b|\bedited\b|\beds?\."
    r"|\béd\.|\bред\.|\bсост\.)\.?(?: (?:von|by|v\.))?",
    re.IGNORECASE)
_UND_ANDERE = re.compile(r"\bu\. ?a\.|\bet al\b\.?", re.IGNORECASE)
_TRENNER_AUTOREN = re.compile(r" ?[/;·•&+|=] ?| (?:und|and|et|u\.) | [-–—] ", re.IGNORECASE)
_BEISTRICH = re.compile(",")
_ZUSATZ = frozenset({"jr", "jun", "junior", "sr", "sen", "senior", "fils", "père", "d.ä", "d.j", "ä", "j"})
_ANFANGSBUCHSTABEN = re.compile(r"(?:\w\.-?)+\w?|\w")
# Für manche Kataloge Platzhalter: In den lockeren Fassungen haben sie nichts verloren
_PLATZHALTER = re.compile(r"[*?^]")


class Fassung(NamedTuple):
    titel: str
    autor: str | None


def titel_bereinigt(titel: str | None) -> str | None:
    """Ohne Klammerzusätze, Bandangabe, Untertitel und zweite Sprache. Bleibt nichts übrig: None."""
    return zerlegt(titel).kurz


def nachname(autor: str | None) -> str | None:
    """Der Nachname des ersten Autors, ohne „(Hg.)“ und Ähnliches."""
    text = ohne_klammern(geordnet(autor))
    text = geordnet(_UND_ANDERE.sub(" ", _HERAUSGEBER.sub(" ", text)))
    erster = text
    # Vor dem ersten Beistrich steht der Nachname oder der ganze erste Autor
    for trenner in (_TRENNER_AUTOREN, _BEISTRICH):
        erster = next(iter(lesbare_teile(erster, trenner)), "")
    for wort in reversed(erster.split()):
        kurz = wort.strip(RAND + "'\"()[]")
        if (any(z.isalpha() for z in kurz) and kurz.casefold() not in _ZUSATZ
                and not _ANFANGSBUCHSTABEN.fullmatch(wort.strip(",;"))):
            return kurz
    return None


def _ohne_platzhalter(text: str | None) -> str | None:
    return geordnet(_PLATZHALTER.sub("", text or "")) or None


def fassungen(titel: str | None, autor: str | None, *, nichtssagend: Collection[str],
              zeichen_mindestens: int, woerter_mit_autor: int,
              woerter_ohne_autor: int) -> tuple[Fassung, ...]:
    """Vom Genauen zum Lockeren: bereinigt mit Nachnamen, dann ohne Autor. Nie die genaue Suche.

    Gesucht wird nur, wenn so viele Wörter des Titels etwas sagen: Sonst kämen beliebige Bücher.
    """
    kurz = _ohne_platzhalter(titel_bereinigt(titel))
    if not kurz:
        return ()
    ohne = {form for wort in nichtssagend for form in vergleichsform(wort).split()}
    eigene = len({w for w in vergleichsform(kurz).split()
                  if len(w) >= zeichen_mindestens and not w.isdigit() and w not in ohne})
    genau = (geordnet(titel), geordnet(autor) or None)
    ergebnis = []
    if eigene >= woerter_mit_autor and (name := _ohne_platzhalter(nachname(autor))):
        ergebnis.append(Fassung(kurz, name))
    if eigene >= woerter_ohne_autor:
        ergebnis.append(Fassung(kurz, None))
    return tuple(f for f in ergebnis if f != genau)
