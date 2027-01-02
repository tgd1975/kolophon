"""Ob eine Sichtung und ein erfasstes Buch dasselbe Buch meinen (contracts/, „Umgestellt oder
doppelt“, Regeln 2 und 4; „Zweites Exemplar“)."""
from difflib import SequenceMatcher

from .bandvergleich import anderer_band
from .buch import Buch
from .vergleich import ARTIKELSPRACHEN, suchformen, vergleichsform
from .zweitexemplar import dasselbe_werk


def _anderer(a: Buch, b: Buch) -> bool:
    """Nennen beide einen Band, aber verschiedene?"""
    return anderer_band(a.titel, {"titel": b.titel, "reihe": b.reihe, "band": b.band}) or bool(
        a.band and b.band and vergleichsform(a.band) != vergleichsform(b.band))


def gleiches_buch(
    sicht: Buch, isbns: frozenset[str], fest: str | None,
    buch: Buch, isbns_des_buchs: frozenset[str], fest_des_buchs: str | None,
) -> bool:
    """Gleiche ISBN, sonst gleicher Titel, Autor und Band. `fest`: die gescannte oder von Hand
    genannte ISBN; über den Titel gilt nie eines mit einer anderen davon."""
    if isbns & isbns_des_buchs:
        return True
    if fest and fest_des_buchs and fest != fest_des_buchs:
        return False
    return dasselbe_werk(sicht, buch) and not _anderer(sicht, buch)


def schluessel(buch: Buch, isbns: frozenset[str]) -> set[tuple[str, str]]:
    """Worüber zwei überhaupt gleich sein können: Wer keinen davon teilt, ist nie `gleiches_buch`.
    So muss nicht jede Sichtung mit jedem Buch verglichen werden."""
    titel = buch.titel or ""
    return {("isbn", isbn) for isbn in isbns} | {
        ("titel", form) for t in (titel, titel.partition(":")[0]) for sprache in ARTIKELSPRACHEN
        for form in suchformen(t, sprache)}


def _formen(buch: Buch) -> set[str]:
    titel = buch.titel or ""
    return {f for t in (titel, titel.partition(":")[0]) for f in suchformen(t, buch.sprache)}


def aehnlicher_titel(a: Buch, b: Buch, ab: float) -> bool:
    """Auch anders gelesen: derselbe ohne Untertitel, oder fast dieselben Zeichen."""
    return any(
        x == y or SequenceMatcher(None, x, y, autojunk=False).ratio() >= ab
        for x in _formen(a) for y in _formen(b))


def widerspricht(gelesen: Buch, geltend: Buch, frueher: Buch, aehnlich_ab: float) -> bool:
    """Widersprechen Titel oder Band der neuen Lesung dem Buch?

    `geltend`: was über das Buch gilt, auch aus Ausgabe und Korrekturen. `frueher`: was von seinem
    Rücken gelesen war; dieselbe Lesung wie damals widerspricht nie.
    """
    if frueher.titel and gelesen.titel and aehnlicher_titel(gelesen, frueher, aehnlich_ab) \
            and not _anderer(gelesen, frueher):
        return False
    buch = geltend if geltend.titel else frueher
    if _anderer(gelesen, buch):
        return True
    if not (gelesen.titel and buch.titel):
        return False
    return not aehnlicher_titel(gelesen, buch, aehnlich_ab)
