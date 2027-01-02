"""Vergleichsform für Titel und Namen: ohne Artikel, Akzente und Satzzeichen."""
import re
import unicodedata
from functools import lru_cache

from .umschrift import umschrift_deutsch, umschrift_iso9

_ARTIKEL = {
    "de": "der die das den dem des ein eine einen einem einer eines",
    "en": "the a an",
    "fr": "le la les un une des",
    "it": "il lo la i gli le un uno una",
    "es": "el la los las lo un una unos unas",
}
_ARTIKEL = {sprache: frozenset(worte.split()) for sprache, worte in _ARTIKEL.items()}
# Kataloge liefern oft dreistellige Kennungen
_DREISTELLIG = {"deu": "de", "ger": "de", "eng": "en", "fra": "fr", "fre": "fr", "ita": "it",
                "spa": "es", "rus": "ru"}
# Artikel mit Apostroph hängen am Wort: L'Été, un'ombra
_ANGEHAENGT = {"fr": ("l'",), "it": ("l'", "un'")}

# Jede Sprache, deren Artikel wegfallen; jede andere verhält sich wie keine
ARTIKELSPRACHEN = (None, *_ARTIKEL)

# Apostrophe und die Weich- und Härtezeichen der ISO-Umschrift verschwinden ersatzlos
_OHNE_ERSATZ = str.maketrans("", "", "'’‘ʼ´`ʹʺ")
_EIGENE_BUCHSTABEN = str.maketrans(
    {"ø": "o", "ł": "l", "đ": "d", "œ": "oe", "æ": "ae", "ё": "е"}
)


def sprachkuerzel(sprache: str | None) -> str:
    """"de-AT", "ger" und "de" sind dieselbe Sprache. Unbekannt: leere Zeichenkette."""
    kurz = (sprache or "").lower().split("-")[0]
    return _DREISTELLIG.get(kurz, kurz)


def lesbar(wert: str | None) -> str | None:
    """Nur Leerzeichen, Striche oder Fragezeichen: nicht gelesen, also leer."""
    return wert if wert and any(z.isalnum() for z in wert) else None


def vergleichsform(titel: str, sprache: str | None = None) -> str:
    """Kleingeschrieben, ohne führenden Artikel der Sprache, ohne Akzente und Satzzeichen."""
    # Erst zerlegen (NFKC), dann ersetzen: Sonst ändert ein zweiter Lauf das Ergebnis
    text = unicodedata.normalize("NFKC", titel).casefold()
    text = _ohne_artikel(text, sprachkuerzel(sprache))
    text = _ohne_akzente(text).casefold()
    text = text.translate(_EIGENE_BUCHSTABEN).translate(_OHNE_ERSATZ)
    # Übrig gebliebene Akzente, etwa Betonungsstriche im Kyrillischen, fallen weg
    text = "".join(z for z in text if not "\u0300" <= z <= "\u036f")
    text = unicodedata.normalize("NFC", text)
    # Andere Zeichen ohne eigene Breite gehören zum Wort, etwa Vokale indischer Schriften
    return " ".join("".join(
        z if z.isalnum() or unicodedata.category(z).startswith("M") else " " for z in text
    ).split())


def ist_artikel(wort: str, sprache: str | None) -> bool:
    return wort.casefold() in _ARTIKEL.get(sprachkuerzel(sprache), ())


@lru_cache(maxsize=100_000)  # Beim Umstellen wird jeder Titel sehr oft verglichen
def suchformen(text: str, sprache: str | None = None) -> frozenset[str]:
    """Original und beide Umschriften, damit die Suche über die Schriften hinweg findet."""
    formen = (vergleichsform(f(text), sprache) for f in (str, umschrift_deutsch, umschrift_iso9))
    return frozenset(form for form in formen if form)


def _ohne_artikel(text: str, sprache: str) -> str:
    anfang = re.search(r"\w", text)
    if not anfang:
        return text
    rest = text[anfang.start() :]
    for artikel in _ANGEHAENGT.get(sprache, ()):
        gerade = rest.replace("’", "'")
        if gerade.startswith(artikel) and re.search(r"\w", gerade[len(artikel) :]):
            return rest[len(artikel) :]
    worte = re.match(r"(\w+)\s+(.*)", rest, re.DOTALL)
    # Ein Titel, der nur aus dem Artikel besteht, bleibt
    if worte and worte[1] in _ARTIKEL.get(sprache, ()) and re.search(r"\w", worte[2]):
        return worte[2]
    return text


def _ohne_akzente(text: str) -> str:
    teile, basis_kyrillisch = [], False
    for zeichen in unicodedata.normalize("NFKD", text):
        if not unicodedata.combining(zeichen):
            basis_kyrillisch = "\u0400" <= zeichen <= "\u052f" and zeichen.isalpha()
        elif not basis_kyrillisch:  # й ist ein eigener Buchstabe, kein и mit Akzent
            continue
        teile.append(zeichen)
    return unicodedata.normalize("NFC", "".join(teile))
