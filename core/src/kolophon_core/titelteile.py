"""Einen Titel zerlegen: was ihn nennt und was nur dabeisteht (Band, Untertitel, Zusätze)."""
import re
from typing import NamedTuple

# Die einzige Liste der Ordnungswörter und römischen Ziffern
ORDNUNGSWOERTER = {"erst": 1, "zweit": 2, "dritt": 3, "viert": 4, "fünft": 5, "sechst": 6, "siebt": 7,
                   "siebent": 7, "acht": 8, "neunt": 9, "zehnt": 10}
ROEMISCHE_ZIFFERN = {"i": 1, "v": 5, "x": 10, "l": 50}
ORDNUNG = rf"(?:{'|'.join(sorted(ORDNUNGSWOERTER, key=len, reverse=True))})e[rsnm]?"
ROEMISCH = f"[{''.join(ROEMISCHE_ZIFFERN)}]{{1,6}}"

_BAND = r"(?:band|bände|bd|teil|tl|volume|vol|tome|tomo|том)"
_ZAHL = rf"(?:\d{{1,3}}|{ROEMISCH})"
# „1-3“, „1 und 2“, „1 - 3“. Folgt dem freistehenden Strich nach der Zahl ein Wort, beginnt dort der
# Untertitel: „Band 1 – 2 Novellen“
_BIS = rf"(?:[-–] ?| [-–](?! )| ?[/+&] ?| (?:und|and|et) | [-–] (?={_ZAHL}\b(?! [^\W\d_])))"
_ZAHLEN = rf"{_ZAHL}\b(?:{_BIS}{_ZAHL}\b)*"
# „2. Band“, „II. Teil“, „Zweiter Band“ und „Band 2“, „Vol. II“. Römische Zahlen davor nur mit Punkt.
# Eine Zahl ohne Punkt gehört nicht zum „Band“, wenn ihm noch eine folgt: „Area 51 Band 2“
BANDANGABE = re.compile(
    rf"\b(?:(?:\d{{1,3}}\.|{ROEMISCH}\.|{ORDNUNG}) ?{_BAND}\b\.?"
    rf"|\d{{1,3}} ?{_BAND}\b(?!\.? ?{_ZAHL}\b)\.?"
    rf"|{_BAND}\b\.? ?{_ZAHLEN}\.?)",
    re.IGNORECASE)

_KLAMMERN = re.compile(r"\([^()]*\)|\[[^\[\]]*\]")
# Nach ihnen folgt der Untertitel oder der Titel in einer zweiten Sprache. Nur mit Leerzeichen,
# damit „Catch-22“, „Er/Sie“ und „12:00“ ganz bleiben
_TRENNER_TITEL = re.compile(r" [-–—/=|·•] | ?: ")

RAND = " -–—:;,./=|·•"


def ordnungszahl(wort: str) -> int | None:
    """„Dritte“ ist 3. None für alles andere, auch „Drıtte“: `ORDNUNG` findet ohne Beachtung der
    Schreibweise, und dann passen auch „ı“ und „İ“ auf „i“."""
    return ORDNUNGSWOERTER.get(re.sub(r"e[rsnm]?$", "", wort.casefold()))


class Teile(NamedTuple):
    kurz: str | None  # der Titel ohne alles andere
    bandangaben: tuple[str, ...]
    weg: tuple[str, ...]  # Klammerzusätze, Untertitel, zweite Sprache


def geordnet(text: str | None) -> str:
    return " ".join((text or "").split())


def ohne_klammern(text: str) -> str:
    return geordnet(_KLAMMERN.sub(" ", text))


def lesbare_teile(text: str, trenner: re.Pattern) -> list[str]:
    """Die Teile, in denen etwas Lesbares steht."""
    teile = (t.strip(RAND) for t in trenner.split(text))
    return [t for t in teile if any(z.isalnum() for z in t)]


def zerlegt(titel: str | None) -> Teile:
    """Nur weggelassen, nie geändert. Bleibt vom Titel nichts übrig, ist `kurz` None."""
    text = geordnet(titel)
    angaben: list[str] = []
    weg: list[str] = []
    # Bis sich nichts mehr ändert: Klammern und Angaben können verschachtelt sein
    while True:
        vorher = text
        weg += (t[0][1:-1] for t in _KLAMMERN.finditer(text))
        text = ohne_klammern(text)
        angaben += (t[0] for t in BANDANGABE.finditer(text))
        teile = lesbare_teile(geordnet(BANDANGABE.sub(" ", text)), _TRENNER_TITEL)
        text = teile[0] if teile else ""
        weg += teile[1:]
        if text == vorher:
            return Teile(text or None, tuple(angaben), tuple(weg))
