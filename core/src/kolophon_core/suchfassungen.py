"""Weitere Fassungen einer Katalogsuche: lockerere, wenn die genaue nichts findet, und zwei Wörter als
eines, wenn kein Treffer den gelesenen Titel nennt.

Aus dem Gelesenen wird nur weggelassen, nie etwas ergänzt oder geraten. Auch beim Zusammenschreiben
zweier Wörter fällt nur der Zwischenraum weg.
"""
import re
import unicodedata
from collections.abc import Collection, Iterable
from typing import NamedTuple

from .titelteile import RAND, geordnet, lesbare_teile, ohne_klammern, zerlegt
from .vergleich import ist_artikel, sprachkuerzel, vergleichsform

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
_WORTGRENZE = re.compile(r"[\s\-\u2010\u2011]+")
_SATZZEICHEN = RAND + "!?'\"„“”‚‘’»«›‹…"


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


def _sagende(titel: str, nichtssagend: Collection[str], zeichen_mindestens: int) -> int:
    """Wie viele verschiedene Wörter des Titels etwas sagen."""
    ohne = {form for wort in nichtssagend for form in vergleichsform(wort).split()}
    return len({w for w in vergleichsform(titel).split()
                if len(w) >= zeichen_mindestens and not w.isdigit() and w not in ohne})


def fassungen(titel: str | None, autor: str | None, *, nichtssagend: Collection[str],
              zeichen_mindestens: int, woerter_mit_autor: int,
              woerter_ohne_autor: int) -> tuple[Fassung, ...]:
    """Vom Genauen zum Lockeren: bereinigt mit Nachnamen, dann ohne Autor. Nie die genaue Suche.

    Gesucht wird nur, wenn so viele Wörter des Titels etwas sagen: Sonst kämen beliebige Bücher.
    """
    kurz = _ohne_platzhalter(titel_bereinigt(titel))
    if not kurz:
        return ()
    eigene = _sagende(kurz, nichtssagend, zeichen_mindestens)
    genau = (geordnet(titel), geordnet(autor) or None)
    ergebnis = []
    if eigene >= woerter_mit_autor and (name := _ohne_platzhalter(nachname(autor))):
        ergebnis.append(Fassung(kurz, name))
    if eigene >= woerter_ohne_autor:
        ergebnis.append(Fassung(kurz, None))
    return tuple(f for f in ergebnis if f != genau)


def zusammengeschrieben(titel: str | None, autor: str | None, sprache: str | None, *,
                        nichtssagend: Collection[str], zeichen_mindestens: int,
                        woerter_mit_autor: int, woerter_ohne_autor: int) -> Fassung | None:
    """Ein deutscher Titel aus zwei Wörtern als eines: Am Rücken steht es oft auf zwei Zeilen.

    Ein Artikel am Anfang zählt nicht mit und fällt weg. Ein Bindestrich trennt wie ein Leerzeichen.
    Mit dem Nachnamen, wenn einer gelesen ist; wie viele der beiden Wörter etwas sagen müssen, ist
    wie bei den anderen Fassungen geregelt.
    """
    if sprachkuerzel(sprache) != "de":
        return None
    kurz = _ohne_platzhalter(titel_bereinigt(titel))
    if not kurz:
        return None
    woerter = unicodedata.normalize("NFC", kurz).split()
    if len(woerter) > 1 and ist_artikel(woerter[0], "de"):
        woerter = woerter[1:]
    teile = [t for w in _WORTGRENZE.split(" ".join(woerter)) if (t := w.strip(_SATZZEICHEN))]
    if len(teile) != 2 or not all(t.isalpha() for t in teile):
        return None
    name = _ohne_platzhalter(nachname(autor))
    mindestens = woerter_mit_autor if name else woerter_ohne_autor
    if _sagende(" ".join(teile), nichtssagend, zeichen_mindestens) < mindestens:
        return None
    return Fassung("".join(teile), name)


def titelform(titel: str | None) -> str:
    """Zum Vergleichen zweier Titel: ohne Untertitel, Zusätze und Zwischenräume."""
    return vergleichsform(titel_bereinigt(titel) or "", "de").replace(" ", "")


def nennt_autor(autor: str | None, katalogautoren: Iterable[str]) -> bool:
    """Steht der Nachname des gelesenen Autors bei einem Autor des Katalogsatzes? Ohne Namen: nein."""
    name = set(vergleichsform(nachname(autor) or "").split())
    return bool(name) and any(name <= set(vergleichsform(a).split()) for a in katalogautoren)


def derselbe_titel(titel: str | None, autor: str | None, katalogtitel: str | None,
                   katalogautoren: Iterable[str]) -> bool:
    """Nennt ein Katalogsatz das gelesene deutsche Buch, getrennt oder zusammengeschrieben?

    Streng, weil ein Nein nur eine Abfrage mehr kostet: Der Titel ohne Untertitel und Zusätze muss
    ganz gleich sein, und ist ein Autor gelesen, muss der Satz dessen Nachnamen nennen.
    """
    gelesen = titelform(titel)
    if not gelesen or titelform(katalogtitel) != gelesen:
        return False
    return not vergleichsform(nachname(autor) or "") or nennt_autor(autor, katalogautoren)
