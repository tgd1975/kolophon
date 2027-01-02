"""Welche von mehreren Ausgaben zum Gelesenen passen: zuerst nach dem Verlag, dann Auflage, dann Seiten.

Ein Merkmal, das auf keine Ausgabe passt, schließt keine aus: Am Rücken steht oft eine Reihe oder
Marke statt des Verlags, und gelesen wird nicht fehlerfrei. Ein weiteres Merkmal ist eine weitere
Funktion in `_MERKMALE`.
"""
import re
import unicodedata
from collections.abc import Mapping, Sequence

from .titelteile import ORDNUNG, ORDNUNGSWOERTER
from .vergleich import vergleichsform


def _formen(worte: str) -> frozenset[str]:
    return frozenset(vergleichsform(wort) for wort in worte.split())


_RECHTSFORM = _formen("gmbh mbh co kg ag ohg ltd inc")
# Sagen nichts darüber, welcher Verlag es ist
_FUELLWOERTER = _RECHTSFORM | _formen(
    "verlag verlage verlags verl buchverlag buchverlage und u and et the de la le les des du der die das den "
    "edition editions éditions ed publishing publishers press books издательство изд")
# Trennen zwei Verlage, sagen aber einem Katalog beim Suchen zu wenig
_GATTUNG = _formen("taschenbuch taschenbücher bücher buch")
# „Dt.“, „Deutscher“ und „Deutsche“ sind dasselbe
_DEUTSCH = _formen("dt deutsch deutsche deutscher deutschen")
_ENDUNGEN = ("verlage", "verlag", "verl")

_WORT = re.compile(r"[^\W_]+")
_AUFLAGE = re.compile(
    rf"(?:(?<!\d)(?P<zahl>\d{{1,3}})(?!\d)(?:st|nd|rd|th|e|re|er|ème)?|\b(?P<wort>{ORDNUNG}))"
    r"(?:[ .,]+[^\W\d_]+){0,3}?[ .,]*\b(?:auflage|aufl|edition|ed\b|éd\b)",
    re.IGNORECASE)


def _ohne_endung(wort: str) -> str:
    """„Taschenbuchverlag“ ist „Taschenbuch“, „Verlag“ bleibt „Verlag“."""
    form = vergleichsform(wort)
    for endung in _ENDUNGEN:
        if form.endswith(endung) and len(form) > len(endung) + 2 and form not in _FUELLWOERTER:
            return wort[: -len(endung)]
    return wort


def _tragende(verlag: str | None) -> list[tuple[str, str]]:
    """Die Wörter, die den Verlag benennen, je wie geschrieben und in der Vergleichsform."""
    ergebnis = []
    for wort in _WORT.findall(unicodedata.normalize("NFC", verlag or "")):
        wort = _ohne_endung(wort)
        form = vergleichsform(wort)
        # Einzelne Buchstaben sind Anfangsbuchstaben von Vornamen
        if len(form) > 1 and form not in _FUELLWOERTER:
            ergebnis.append((wort, form))
    return ergebnis


def _worte(verlag: str | None) -> frozenset[str]:
    return frozenset("deutsch" if form in _DEUTSCH else form for _, form in _tragende(verlag))


def _kuerzel(verlag: str | None) -> str:
    """Die Anfangsbuchstaben aller Wörter: „Dt. Taschenbuch-Verl.“ ist „dtv“."""
    formen = vergleichsform(verlag or "").split()
    return "".join(f[0] for f in formen if f not in _RECHTSFORM) if len(formen) > 1 else ""


def _ist_kuerzel(kurz: str | None, lang: str | None) -> bool:
    formen = vergleichsform(kurz or "").split()
    return len(formen) == 1 and len(formen[0]) >= 3 and formen[0] == _kuerzel(lang)


def verlag_suchworte(verlag: str | None) -> str | None:
    """Womit ein Katalog nach dem Verlag gefragt wird: nur die Wörter, die ihn benennen.

    Bleibt nur „Deutsch…“, stehen die Anfangsbuchstaben dafür. Bleibt nichts: None.
    """
    worte = [(wort, form) for wort, form in _tragende(verlag) if form not in _GATTUNG]
    if worte and all(form in _DEUTSCH for _, form in worte):
        return _kuerzel(verlag) or None
    return " ".join(wort for wort, _ in worte) or None


def auflagennummer(auflage: str | None) -> int | None:
    """Die eine Auflage, die ein Text nennt. Tausender zählen nicht; zwei verschiedene: None."""
    nummern = set()
    for treffer in _AUFLAGE.finditer(auflage or ""):
        if treffer["zahl"]:
            nummern.add(int(treffer["zahl"]))
        else:
            nummern.add(ORDNUNGSWOERTER[re.sub(r"e[rsnm]?$", "", treffer["wort"].casefold())])
    return nummern.pop() if len(nummern) == 1 else None


def _rang_verlag(gelesen: Mapping, ausgabe: Mapping) -> int:
    """2: Alles Gelesene steckt im Verlag oder in der Reihe. 1: Der Katalog nennt nur einen Teil davon."""
    worte = _worte(gelesen.get("verlag"))
    if not worte:
        return 0
    verlag, reihe = ausgabe.get("verlag"), ausgabe.get("reihe")
    if (worte <= _worte(verlag) or worte <= _worte(reihe)
            or _ist_kuerzel(gelesen["verlag"], verlag) or _ist_kuerzel(verlag, gelesen["verlag"])):
        return 2
    return 1 if _worte(verlag) and _worte(verlag) < worte else 0


def _rang_auflage(gelesen: Mapping, ausgabe: Mapping) -> int:
    nummer = auflagennummer(gelesen.get("auflage"))
    return int(nummer is not None and nummer == auflagennummer(ausgabe.get("auflage")))


def _rang_seiten(gelesen: Mapping, ausgabe: Mapping) -> int:
    return int(gelesen.get("seiten") is not None and gelesen.get("seiten") == ausgabe.get("seiten"))


_MERKMALE = (_rang_verlag, _rang_auflage, _rang_seiten)


def verlag_passt(verlag: str | None, ausgabe: Mapping) -> bool:
    """Nennt die Ausgabe den gelesenen Verlag, ganz oder zum Teil, als Verlag oder Reihe?"""
    return _rang_verlag({"verlag": verlag}, ausgabe) > 0


def passende(gelesen: Mapping, ausgaben: Sequence[Mapping]) -> tuple[int, ...]:
    """Die Plätze der Ausgaben, die nach dem Gelesenen in Frage bleiben.

    `gelesen` und jede Ausgabe nennen, was sie haben, unter `verlag`, `auflage` und `seiten`, eine
    Ausgabe auch ihre `reihe`.
    """
    uebrig = list(range(len(ausgaben)))
    for rang in _MERKMALE:
        raenge = {i: rang(gelesen, ausgaben[i]) for i in uebrig}
        if bester := max(raenge.values(), default=0):
            uebrig = [i for i in uebrig if raenge[i] == bester]
    return tuple(uebrig)
