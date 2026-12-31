"""Lockerere Fassungen einer Katalogsuche, für den Fall, dass die genaue nichts findet.

Aus dem Gelesenen wird nur weggelassen, nie etwas ergänzt oder geraten.
"""
import re
from collections.abc import Collection, Iterable
from typing import NamedTuple

from .vergleich import vergleichsform

_KLAMMERN = re.compile(r"\([^()]*\)|\[[^\[\]]*\]")

_BAND = r"(?:band|bände|bd|teil|tl|volume|vol|tome|tomo|том)"
_ZAHL = r"(?:\d{1,3}|[ivxl]{1,6})"
_ZAHLEN = rf"{_ZAHL}\b(?: ?[-–/+&] ?{_ZAHL}\b| (?:und|and|et) {_ZAHL}\b)*"
_ORDNUNG = r"(?:erst|zweit|dritt|viert|fünft|sechst|siebt|siebent|acht|neunt|zehnt)(?:e[rsnm]?)"
# „2. Band“, „II. Teil“, „Zweiter Band“ und „Band 2“, „Vol. II“. Römische Zahlen davor nur mit Punkt
_BANDANGABE = re.compile(
    rf"\b(?:(?:\d{{1,3}}\.?|[ivxl]{{1,6}}\.|{_ORDNUNG}) ?{_BAND}\b\.?|{_BAND}\b\.? ?{_ZAHLEN}\.?)",
    re.IGNORECASE)

_ZIFFERN = r"(?<!\w)\d{1,3}(?!\w)"
_EINZELN = re.compile(
    rf"(?P<von>{_ZIFFERN}) ?[-–] ?(?P<bis>{_ZIFFERN})|(?P<zahl>{_ZIFFERN})"
    rf"|\b(?P<wort>[ivx]{{1,6}}|{_ORDNUNG})\b", re.IGNORECASE)
_STAEMME = ("erst", "zweit", "dritt", "viert", "fünft", "sechst", "sieb", "acht", "neunt", "zehnt")
_ROEMISCH = {"i": 1, "v": 5, "x": 10}

# Nach ihnen folgt der Untertitel oder der Titel in einer zweiten Sprache. Nur mit Leerzeichen,
# damit „Catch-22“, „Er/Sie“ und „12:00“ ganz bleiben
_TRENNER_TITEL = re.compile(r" [-–—/=|·•] | ?: ")

_HERAUSGEBER = re.compile(
    r"(?:\bherausgegeben\b|\bherausgeber(?:in(?:nen)?)?\b|\bhrsg\b|\bhgg?\b|\bedited\b|\beds?\."
    r"|\béd\.|\bред\.|\bсост\.)\.?(?: (?:von|by|v\.))?",
    re.IGNORECASE)
_UND_ANDERE = re.compile(r"\bu\. ?a\.|\bet al\b\.?", re.IGNORECASE)
_TRENNER_AUTOREN = re.compile(r" ?[/;·•&+|=] ?| (?:und|and|et|u\.) | [-–—] ", re.IGNORECASE)
_ZUSATZ = frozenset({"jr", "jun", "junior", "sr", "sen", "senior", "fils", "père", "d.ä", "d.j", "ä", "j"})
_ANFANGSBUCHSTABEN = re.compile(r"(?:\w\.-?)+\w?|\w")

_RAND = " -–—:;,./=|·•"


class Fassung(NamedTuple):
    titel: str
    autor: str | None


def _geordnet(text: str | None) -> str:
    return " ".join((text or "").split())


def _erster_teil(text: str, trenner: re.Pattern) -> str:
    """Der erste Teil, in dem etwas Lesbares steht."""
    teile = (t.strip(_RAND) for t in trenner.split(text))
    return next((t for t in teile if any(z.isalnum() for z in t)), "")


def titel_bereinigt(titel: str | None) -> str | None:
    """Ohne Klammerzusätze, Bandangabe, Untertitel und zweite Sprache. Bleibt nichts übrig: None."""
    text = _geordnet(titel)
    # Bis sich nichts mehr ändert: Klammern und Angaben können verschachtelt sein
    while True:
        vorher = text
        text = _geordnet(_KLAMMERN.sub(" ", text))
        text = _geordnet(_BANDANGABE.sub(" ", text))
        text = _erster_teil(text, _TRENNER_TITEL)
        if text == vorher:
            return text or None


def _zahl(wort: str) -> int | None:
    """Eine römische Zahl bis 39 oder ein Ordnungswort."""
    wort = wort.casefold()
    for nummer, stamm in enumerate(_STAEMME, 1):
        if wort.startswith(stamm):
            return nummer
    # Ohne Beachtung der Schreibweise passt auch „ı“ auf „i“
    if not set(wort) <= _ROEMISCH.keys():
        return None
    werte = [_ROEMISCH[z] for z in wort]
    return sum(-w if w < max(werte[i:]) else w for i, w in enumerate(werte))


def _zahlen(text: str) -> set[int]:
    zahlen: set[int] = set()
    for treffer in _EINZELN.finditer(text):
        if treffer["von"]:
            von, bis = int(treffer["von"]), int(treffer["bis"])
            zahlen |= set(range(von, bis + 1)) or {von, bis}
        else:
            zahlen.add(int(treffer["zahl"]) if treffer["zahl"] else _zahl(treffer["wort"]))
    return zahlen - {None}


def _bandnummern(titel: str | None) -> set[int]:
    """Die Nummern der Bandangaben in einem Titel."""
    return set().union(*(_zahlen(t[0]) for t in _BANDANGABE.finditer(_geordnet(titel))))


def anderer_band(gelesen: str | None, titel: str | None, zaehlung: Iterable[str] = (),
                 reihe: str | None = None, nummer: str | None = None) -> bool:
    """Nennen Gelesenes und Ausgabe je eine Bandnummer, aber keine gemeinsame?

    `titel` und `zaehlung`: der Titel der Ausgabe und die Bandzählung des Katalogs. Die `nummer`
    in der `reihe` zählt nur, wenn die Reihe wie das gelesene Werk heißt: Sonst ist es die einer
    Verlagsreihe. Nennt eine Seite keine Nummer, ist es kein Widerspruch.
    """
    eine = _bandnummern(gelesen)
    if nummer and reihe and vergleichsform(reihe) == vergleichsform(titel_bereinigt(gelesen) or ""):
        zaehlung = (*zaehlung, nummer)
    andere = _bandnummern(titel).union(*(_zahlen(z) for z in zaehlung))
    return bool(eine and andere and not eine & andere)


def nachname(autor: str | None) -> str | None:
    """Der Nachname des ersten Autors, ohne „(Hg.)“ und Ähnliches."""
    text = _geordnet(_KLAMMERN.sub(" ", _geordnet(autor)))
    text = _geordnet(_UND_ANDERE.sub(" ", _HERAUSGEBER.sub(" ", text)))
    erster = _erster_teil(text, _TRENNER_AUTOREN)
    # Vor dem ersten Beistrich steht der Nachname oder der ganze erste Autor
    erster = _erster_teil(erster, re.compile(","))
    for wort in reversed(erster.split()):
        kurz = wort.strip(_RAND + "'\"()[]")
        if kurz and kurz.casefold() not in _ZUSATZ and not _ANFANGSBUCHSTABEN.fullmatch(wort.strip(",;")):
            return kurz
    return None


def _sagt_genug(titel: str, nichtssagend: Collection[str], woerter_mindestens: int) -> bool:
    """Ohne Autor kämen sonst beliebige Bücher."""
    ohne = {form for wort in nichtssagend for form in vergleichsform(wort).split()}
    eigene = {w for w in vergleichsform(titel).split() if len(w) >= 3 and not w.isdigit() and w not in ohne}
    return len(eigene) >= woerter_mindestens


def fassungen(titel: str | None, autor: str | None, *, nichtssagend: Collection[str],
              woerter_mindestens: int) -> tuple[Fassung, ...]:
    """Vom Genauen zum Lockeren: bereinigt mit Nachnamen, dann ohne Autor. Nie die genaue Suche."""
    kurz = titel_bereinigt(titel)
    if not kurz:
        return ()
    genau = (_geordnet(titel), _geordnet(autor) or None)
    ergebnis = []
    if name := nachname(autor):
        ergebnis.append(Fassung(kurz, name))
    if _sagt_genug(kurz, nichtssagend, woerter_mindestens):
        ergebnis.append(Fassung(kurz, None))
    return tuple(f for f in ergebnis if f != genau)
