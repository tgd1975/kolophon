"""Welche von mehreren Ausgaben zum Gelesenen passen: zuerst nach dem Verlag, dann Auflage, dann Seiten.

Ein Merkmal, das auf keine Ausgabe passt, schließt keine aus: Am Rücken steht oft eine Reihe oder
Marke statt des Verlags, und gelesen wird nicht fehlerfrei. Ein weiteres Merkmal ist eine weitere
Funktion in `_MERKMALE`.

Gleichwertig sind zwei Ausgaben, die nichts am Buch Gelesene unterscheidet: Dann wählt niemand
zwischen ihnen, sondern ein Mensch wird gefragt.
"""
import re
import unicodedata
from collections.abc import Mapping, Sequence

from .bandvergleich import anderer_band
from .suchfassungen import nachname, titel_bereinigt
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


def _rang_jahr(gelesen: Mapping, ausgabe: Mapping) -> int:
    return int(gelesen.get("jahr") is not None and gelesen["jahr"] == ausgabe.get("erscheinungsjahr"))


def _rang_autor(gelesen: Mapping, ausgabe: Mapping) -> int:
    name = set(vergleichsform(nachname(gelesen.get("autor")) or "").split())
    return int(bool(name) and any(name <= set(vergleichsform(a).split()) for a in ausgabe.get("autoren") or ()))


def _rang_sprache(gelesen: Mapping, ausgabe: Mapping) -> int:
    """Nur eine genannte andere Sprache spricht gegen eine Ausgabe, eine fehlende nicht."""
    genannt = gelesen.get("sprache"), ausgabe.get("sprache")
    return int(all(genannt) and genannt[0] != genannt[1])


def _rang_wortlaut(gelesen: Mapping, ausgabe: Mapping) -> int:
    """Die Auflage wörtlich wie gelesen: „6.-8. Tsd.“ nennt keine Auflagennummer."""
    auflage = vergleichsform(gelesen.get("auflage") or "")
    return int(bool(auflage) and auflage == vergleichsform(ausgabe.get("auflage") or ""))


def _rang_band(gelesen: Mapping, ausgabe: Mapping) -> int:
    return int(anderer_band(gelesen.get("titel"), ausgabe))


# Was am Buch gelesen sein kann und zwei Ausgaben unterscheidet
_GELESENES = (*_MERKMALE, _rang_wortlaut, _rang_jahr, _rang_autor, _rang_sprache, _rang_band)


def _titelform(ausgabe: Mapping) -> str:
    return vergleichsform(titel_bereinigt(ausgabe.get("titel")) or "", "de").replace(" ", "")


def _auflage(ausgabe: Mapping) -> int | str:
    return auflagennummer(ausgabe.get("auflage")) or vergleichsform(ausgabe.get("auflage") or "")


# Fehlt eine dieser Angaben auf einer Seite, widersprechen sich zwei Sätze darin nicht
_NUR_WENN_BEIDE = ("reihe", "band", "seiten", "bandzaehlung", "teiltitel", "untertitel")


def _dieselbe_ausgabe(a: Mapping, b: Mapping) -> bool:
    """Gleiche ISBN, oder ohne zwei ISBN dieselben Angaben, auch aus zwei Katalogen."""
    if a.get("isbn") and b.get("isbn"):
        return a["isbn"] == b["isbn"]
    return (_worte(a.get("verlag")) == _worte(b.get("verlag"))
            and a.get("erscheinungsjahr") == b.get("erscheinungsjahr")
            and _auflage(a) == _auflage(b)
            and all(a[n] == b[n] for n in _NUR_WENN_BEIDE if a.get(n) and b.get(n)))


def gleichwertige(gelesen: Mapping, ausgaben: Sequence[Mapping], gewaehlt: int) -> tuple[int, ...]:
    """Die Plätze anderer Ausgaben, die nichts Gelesenes von der gewählten unterscheidet.

    `gelesen` nennt, was es hat, unter `titel`, `autor`, `verlag`, `jahr`, `auflage`, `seiten` und
    `sprache`, eine Ausgabe ihre Angaben wie in `passende` und `bandvergleich`. Ausgaben mit
    anderem Titel unterscheidet schon der Titel.
    """
    wahl = ausgaben[gewaehlt]
    titel, raenge = _titelform(wahl), [rang(gelesen, wahl) for rang in _GELESENES]
    return tuple(
        i for i, andere in enumerate(ausgaben)
        if i != gewaehlt and _titelform(andere) == titel
        and [rang(gelesen, andere) for rang in _GELESENES] == raenge
        and not _dieselbe_ausgabe(wahl, andere))
