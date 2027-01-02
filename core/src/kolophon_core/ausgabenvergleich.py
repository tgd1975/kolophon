"""Welche von mehreren Ausgaben zum Gelesenen passen: zuerst Autor, Sprache und Band, dann Verlag,
Auflage und Erscheinungsjahr.

Jedes Merkmal ist eine Funktion in `_MERKMALE`; je höher ihr Rang, desto besser passt die Ausgabe.
Ein Merkmal, das auf keine Ausgabe passt, schließt keine aus: Am Rücken steht oft eine Reihe oder
Marke statt des Verlags, und gelesen wird nicht fehlerfrei.

Mehrere Sätze mit derselben ISBN zählen als einer (`zusammengelegt`). Bleiben danach verschiedene
Ausgaben mit demselben Titel übrig, wählt niemand zwischen ihnen, sondern ein Mensch wird gefragt
(`gleichwertige`).
"""
import re
import unicodedata
from collections.abc import Mapping, Sequence
from itertools import combinations

from .bandvergleich import anderer_band
from .suchfassungen import nennt_autor, titelform
from .titelteile import ORDNUNG, ordnungszahl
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
        nummern.add(int(treffer["zahl"]) if treffer["zahl"] else ordnungszahl(treffer["wort"]))
    nummern.discard(None)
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
    """2: die Auflage wörtlich wie gelesen („6.-8. Tsd.“ nennt keine Nummer). 1: dieselbe Nummer."""
    auflage = vergleichsform(gelesen.get("auflage") or "")
    if auflage and auflage == vergleichsform(ausgabe.get("auflage") or ""):
        return 2
    nummer = auflagennummer(gelesen.get("auflage"))
    return int(nummer is not None and nummer == auflagennummer(ausgabe.get("auflage")))


def _rang_jahr(gelesen: Mapping, ausgabe: Mapping) -> int:
    return int(gelesen.get("jahr") is not None and gelesen["jahr"] == ausgabe.get("erscheinungsjahr"))


def _rang_autor(gelesen: Mapping, ausgabe: Mapping) -> int:
    return int(nennt_autor(gelesen.get("autor"), ausgabe.get("autoren") or ()))


def andere_sprache(gelesen: Mapping, ausgabe: Mapping) -> bool:
    """Nur eine genannte andere Sprache; eine fehlende spricht nicht gegen die Ausgabe."""
    genannt = gelesen.get("sprache"), ausgabe.get("sprache")
    return all(genannt) and genannt[0] != genannt[1]


def _rang_sprache(gelesen: Mapping, ausgabe: Mapping) -> int:
    return int(not andere_sprache(gelesen, ausgabe))


def _rang_band(gelesen: Mapping, ausgabe: Mapping) -> int:
    return int(not anderer_band(gelesen.get("titel"), ausgabe))


# Der Reihe nach: erst, was auf ein anderes Buch deutet, dann, was die Ausgabe unterscheidet
_MERKMALE = (_rang_autor, _rang_sprache, _rang_band, _rang_verlag, _rang_auflage, _rang_jahr)


def verlag_passt(verlag: str | None, ausgabe: Mapping) -> bool:
    """Nennt die Ausgabe den gelesenen Verlag, ganz oder zum Teil, als Verlag oder Reihe?"""
    return _rang_verlag({"verlag": verlag}, ausgabe) > 0


def passende(gelesen: Mapping, ausgaben: Sequence[Mapping]) -> tuple[int, ...]:
    """Die Plätze der Ausgaben, die nach dem Gelesenen in Frage bleiben.

    `gelesen` nennt, was es hat, unter `titel`, `autor`, `sprache`, `verlag`, `auflage` und `jahr`,
    eine Ausgabe ihre Angaben wie der Katalog, dazu was `bandvergleich` braucht.
    """
    uebrig = list(range(len(ausgaben)))
    for rang in _MERKMALE:
        raenge = {i: rang(gelesen, ausgaben[i]) for i in uebrig}
        if bester := max(raenge.values(), default=0):
            uebrig = [i for i in uebrig if raenge[i] == bester]
    return tuple(uebrig)


def _form(wert) -> str:
    return vergleichsform(" ".join(wert) if isinstance(wert, (list, tuple)) else str(wert))


# Fehlt eine dieser Angaben auf einer Seite, widersprechen sich zwei Sätze darin nicht
_NUR_WENN_BEIDE = ("erscheinungsjahr", "reihe", "band", "seiten", "bandzaehlung", "teiltitel", "untertitel")


def _derselbe_verlag(a: str | None, b: str | None) -> bool:
    return _worte(a) == _worte(b) or _ist_kuerzel(a, b) or _ist_kuerzel(b, a)


def _vertraegliche_auflagen(a: str | None, b: str | None) -> bool:
    if a and b:
        return (auflagennummer(a) or _form(a)) == (auflagennummer(b) or _form(b))
    # Die erste Auflage nennt oft niemand
    return not (a or b) or auflagennummer(a or b) == 1


def _derselbe_band(a: Mapping, b: Mapping) -> bool:
    """Kein Widerspruch im Band: Ein mehrbändiges Werk kann eine ISBN haben."""
    # Nennt nur der Titel den Band, fehlt er in `titelform`
    return (not (anderer_band(a.get("titel"), b) or anderer_band(b.get("titel"), a))
            and all(_form(a[n]) == _form(b[n]) for n in ("band", "bandzaehlung", "teiltitel") if a.get(n) and b.get(n)))


def _dieselbe_ausgabe(a: Mapping, b: Mapping) -> bool:
    """Gleiche ISBN und derselbe Band, oder ohne zwei ISBN Angaben, die sich nicht widersprechen, auch
    aus zwei Katalogen."""
    if a.get("isbn") and b.get("isbn"):
        return a["isbn"] == b["isbn"] and _derselbe_band(a, b)
    return (_derselbe_verlag(a.get("verlag"), b.get("verlag"))
            and _vertraegliche_auflagen(a.get("auflage"), b.get("auflage"))
            and all(_form(a[n]) == _form(b[n]) for n in _NUR_WENN_BEIDE if a.get(n) and b.get(n)))


def gleichwertige(gelesen: Mapping, ausgaben: Sequence[Mapping], gewaehlt: int) -> tuple[int, ...]:
    """Die Plätze der Ausgaben, die neben der gewählten nach `passende` übrig sind und denselben Titel
    nennen. Leer, wenn sie mit der gewählten alle dieselbe Ausgabe sind.

    Ausgaben mit anderem Titel unterscheidet schon der Titel.
    """
    titel = titelform(ausgaben[gewaehlt].get("titel"))
    uebrig = tuple(i for i in passende(gelesen, ausgaben)
                   if i != gewaehlt and titelform(ausgaben[i].get("titel")) == titel)
    alle = [ausgaben[i] for i in (gewaehlt, *uebrig)]
    return () if all(_dieselbe_ausgabe(a, b) for a, b in combinations(alle, 2)) else uebrig


def _ein_eintrag(a: Mapping, b: Mapping) -> bool:
    """Dieselbe ISBN, derselbe Titel und derselbe Band.

    Sätze ohne ISBN bleiben einzeln: Oft nennen sie so wenig, dass nichts sie zu unterscheiden scheint.
    """
    return (a.get("isbn") is not None and a.get("isbn") == b.get("isbn")
            and titelform(a.get("titel")) == titelform(b.get("titel")) and _derselbe_band(a, b))


# Worin sich die Sätze einer Ausgabe widersprechen können, je mit der Form zum Vergleichen
_STRITTIG = {"auflage": lambda a: auflagennummer(a) or _form(a), "erscheinungsjahr": int}


def leerfelder() -> tuple[tuple[str, ...], ...]:
    """Was in einem zusammengelegten Eintrag leer sein kann: jede Auswahl der strittigen Felder, in der
    Reihenfolge, in der `zusammengelegt` sie nennt."""
    return tuple(wahl for n in range(1, len(_STRITTIG) + 1) for wahl in combinations(_STRITTIG, n))


def zusammengelegt(gelesen: Mapping, ausgaben: Sequence[Mapping]) -> tuple[tuple[int, tuple[str, ...]], ...]:
    """Sätze derselben ISBN als ein Eintrag, in der Reihenfolge ihres ersten Satzes: der Platz des
    Satzes, der am besten zum Gelesenen passt, und die Felder, die leer bleiben: worin sich die passenden
    widersprechen, und daneben, was nur ein Teil von ihnen nennt.

    `gelesen` und `ausgaben` wie in `passende`.
    """
    gruppen: list[list[int]] = []
    for i, ausgabe in enumerate(ausgaben):
        for gruppe in gruppen:
            if all(_ein_eintrag(ausgabe, ausgaben[j]) for j in gruppe):
                gruppe.append(i)
                break
        else:
            gruppen.append([i])
    ergebnis = []
    for gruppe in gruppen:
        beste = [gruppe[i] for i in passende(gelesen, [ausgaben[j] for j in gruppe])]
        # Unter gleich passenden der vollständigste
        vertreter = min(beste, key=lambda i: [not ausgaben[i].get(n) for n in ("erscheinungsjahr", "auflage")])
        werte = {feld: [form(ausgaben[i][feld]) for i in beste if ausgaben[i].get(feld)]
                 for feld, form in _STRITTIG.items()}
        strittig = {feld for feld, genannt in werte.items() if len(set(genannt)) > 1}
        # Neben einem strittigen Feld gehört eines, das nur ein Teil nennt, vielleicht nur zu einem davon
        leer = tuple(feld for feld, genannt in werte.items() if feld in strittig or (
            strittig and ausgaben[vertreter].get(feld) and len(genannt) < len(beste)))
        ergebnis.append((vertreter, leer))
    return tuple(ergebnis)
