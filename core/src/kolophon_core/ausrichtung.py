"""Überlappende Fotos eines Bodens auf eine gemeinsame Skala bringen.

Ohne Bewegungsdaten steht der Versatz nur in den Bildern selbst: Gleich gelesene Rücken
geben Versatz und Maßstab vor, die Lage aller übrigen Rücken muss dazu passen. Lässt sich
das nicht eindeutig sagen, beginnt ein neuer Abschnitt. Geraten wird nicht.
"""
from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import product
from statistics import median

from .funde import Ausschnitt, Fund
from .geometrie import ueberlappung
from .schwellen import Schwellen
from .vergleich import vergleichsform
from .zusammenfuehren import baende_vertraeglich


@dataclass(frozen=True)
class Foto:
    kennung: str
    funde: tuple[Fund, ...]  # links und rechts als Anteil der Bildbreite


@dataclass(frozen=True)
class Abschnitt:
    """Fotos mit gesichertem Anschluss, auf der Skala des ersten."""

    funde: tuple[Fund, ...]
    ausschnitte: tuple[Ausschnitt, ...]


@dataclass(frozen=True)
class _Lage:
    massstab: float
    versatz: float
    paare: frozenset[tuple[str, str]]
    punkte: int
    widersprueche: int
    anker: bool  # ein Titel, der in beiden Fotos nur einmal vorkommt


def ausrichten(fotos: Sequence[Foto], schwellen: Schwellen) -> tuple[Abschnitt, ...]:
    """`fotos` in Aufnahmereihenfolge. Mehr als ein Abschnitt: Anschluss unsicher."""
    abschnitte: list[Abschnitt] = []
    vorher: Ausschnitt | None = None
    for foto in fotos:
        lage = None
        if vorher:
            davor = [f for f in abschnitte[-1].funde if f.foto == vorher.foto]
            lage = _lage(davor, vorher, foto, schwellen)
        massstab, versatz = (lage.massstab, lage.versatz) if lage else (1.0, 0.0)
        funde = tuple(_verschoben(f, massstab, versatz) for f in foto.funde)
        vorher = Ausschnitt(foto.kennung, versatz, versatz + massstab)
        if lage:
            alt = abschnitte[-1]
            abschnitte[-1] = Abschnitt(alt.funde + funde, alt.ausschnitte + (vorher,))
        else:
            abschnitte.append(Abschnitt(funde, (vorher,)))
    return tuple(abschnitte)


def _verschoben(fund: Fund, massstab: float, versatz: float) -> Fund:
    return replace(fund, links=massstab * fund.links + versatz,
                   rechts=massstab * fund.rechts + versatz)


def _lesung(fund: Fund) -> tuple[str, str] | None:
    if not fund.titel:
        return None
    return vergleichsform(fund.titel, fund.sprache), vergleichsform(fund.band or "")


def _mitte(fund: Fund) -> float:
    return (fund.links + fund.rechts) / 2


def _lage(davor: list[Fund], ausschnitt: Ausschnitt, foto: Foto, schwellen: Schwellen) -> _Lage | None:
    lesungen_davor = [_lesung(f) for f in davor]
    lesungen = [_lesung(f) for f in foto.funde]
    einmalig = {l for l in lesungen if l and lesungen.count(l) == 1 and lesungen_davor.count(l) == 1}
    bisher = ausschnitt.rechts - ausschnitt.links  # Maßstab des Fotos davor
    grenze = 1 + schwellen.massstab_abweichung_hoechstens

    lagen: dict[frozenset, _Lage] = {}
    for a, b in product(davor, foto.funde):
        if _lesung(a) is None or _lesung(a) != _lesung(b):
            continue
        if a.links == a.rechts or b.links == b.rechts:
            continue
        massstab = (a.rechts - a.links) / (b.rechts - b.links)
        if not bisher / grenze <= massstab <= bisher * grenze:
            continue
        versatz = _mitte(a) - massstab * _mitte(b)
        paare = _paare(davor, foto.funde, massstab, versatz, schwellen)
        if len(paare) > 1:  # mit allen Paaren genauer als aus einem Rücken
            massstab, versatz = _ausgleich(paare) or (massstab, versatz)
            paare = _paare(davor, foto.funde, massstab, versatz, schwellen)
        if not paare or not bisher / grenze <= massstab <= bisher * grenze:
            continue
        lage = _bewerten(davor, ausschnitt, foto, massstab, versatz, paare, einmalig)
        if lage.punkte > 0:
            lagen.setdefault(lage.paare, lage)

    if not lagen:
        return None
    hoechste = max(l.punkte for l in lagen.values())
    beste = [l for l in lagen.values() if l.punkte == hoechste]
    if len(beste) > 1:
        return None
    # Ohne einmaligen Titel zählt nur eine Lage, zu der es keine widerspruchsfreie andere gibt
    if not beste[0].anker and sum(not l.widersprueche for l in lagen.values()) > 1:
        return None
    return beste[0]


def _paare(davor, funde, massstab, versatz, schwellen) -> list[tuple[Fund, Fund]]:
    """Rücken, die bei dieser Lage aufeinander liegen. `b` bleibt unverschoben."""
    kandidaten = []
    for a, b in product(davor, funde):
        neu = _verschoben(b, massstab, versatz)
        anteil = ueberlappung(a.links, a.rechts, neu.links, neu.rechts)
        if anteil >= schwellen.ueberlappung_mindestens and baende_vertraeglich(a, b):
            kandidaten.append((-anteil, a.kennung, b.kennung, a, b))
    paare, vergeben = [], set()
    for _, ka, kb, a, b in sorted(kandidaten, key=lambda k: k[:3]):
        if ("a", ka) not in vergeben and ("b", kb) not in vergeben:
            vergeben |= {("a", ka), ("b", kb)}
            paare.append((a, b))
    return paare


def _ausgleich(paare) -> tuple[float, float] | None:
    """Ausgleichsgerade durch die Mitten der gleich gelesenen Paare."""
    punkte = [(_mitte(b), _mitte(a)) for a, b in paare if _lesung(a) and _lesung(a) == _lesung(b)]
    if len(punkte) < 2:
        return None
    x_mittel = sum(x for x, _ in punkte) / len(punkte)
    y_mittel = sum(y for _, y in punkte) / len(punkte)
    streuung = sum((x - x_mittel) ** 2 for x, _ in punkte)
    if not streuung:
        return None
    massstab = sum((x - x_mittel) * (y - y_mittel) for x, y in punkte) / streuung
    if massstab <= 0:
        return None
    return massstab, median(y - massstab * x for x, y in punkte)


def _bewerten(davor, ausschnitt, foto, massstab, versatz, paare, einmalig) -> _Lage:
    gleich = sum(1 for a, b in paare if _lesung(a) and _lesung(a) == _lesung(b))
    widersprueche = sum(
        1 for a, b in paare if _lesung(a) and _lesung(b) and _lesung(a) != _lesung(b)
    )
    # Ein Rücken, den beide Fotos zeigen müssten, aber nur eines hat, spricht dagegen
    links = max(ausschnitt.links, versatz)
    rechts = min(ausschnitt.rechts, versatz + massstab)
    gepaart = {a.kennung for a, _ in paare} | {b.kennung for _, b in paare}
    allein = sum(
        1 for f in davor + [_verschoben(f, massstab, versatz) for f in foto.funde]
        if f.kennung not in gepaart and links <= f.links and f.rechts <= rechts
    )
    return _Lage(
        massstab, versatz,
        frozenset((a.kennung, b.kennung) for a, b in paare),
        punkte=gleich - widersprueche - allein,
        widersprueche=widersprueche,
        anker=any(_lesung(a) == _lesung(b) and _lesung(a) in einmalig for a, b in paare),
    )
