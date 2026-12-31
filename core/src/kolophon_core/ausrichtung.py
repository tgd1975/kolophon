"""Überlappende Fotos eines Bodens auf eine gemeinsame Skala bringen.

Ohne Bewegungsdaten steht der Versatz nur in den Bildern selbst: Gleich gelesene Rücken
geben Versatz und Maßstab vor, die Lage aller übrigen Rücken muss dazu passen. Lässt sich
das nicht eindeutig sagen, beginnt ein neuer Abschnitt. Geraten wird nicht.
"""
from bisect import bisect_left
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace
from statistics import median

from .funde import Ausschnitt, Fund, eindeutig
from .geometrie import ueberlappung
from .schwellen import Grenzen, Schwellen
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


def ausrichten(
    fotos: Sequence[Foto], schwellen: Schwellen, grenzen: Grenzen
) -> tuple[Abschnitt, ...]:
    """`fotos` in Aufnahmereihenfolge. Mehr als ein Abschnitt: Anschluss unsicher.

    Die Reihenfolge der Funde in einem Foto und doppelte Lieferungen ändern nichts.
    """
    je_foto: dict[str, list[Fund]] = {}
    for foto in fotos:
        je_foto.setdefault(foto.kennung, []).extend(foto.funde)

    abschnitte: list[Abschnitt] = []
    vorher: Ausschnitt | None = None
    for kennung, roh in je_foto.items():
        neue = eindeutig(roh)
        lage = None
        if vorher:
            davor = [f for f in abschnitte[-1].funde if f.foto == vorher.foto]
            # Darüber wird der Vergleich zu teuer und zu unsicher
            if max(len(davor), len(neue)) <= grenzen.funde_je_foto:
                lage = _lage(davor, vorher, neue, schwellen)
        massstab, versatz = (lage.massstab, lage.versatz) if lage else (1.0, 0.0)
        funde = tuple(_verschoben(f, massstab, versatz) for f in neue)
        vorher = Ausschnitt(kennung, versatz, versatz + massstab)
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


def _lage(
    davor: list[Fund], ausschnitt: Ausschnitt, neue: list[Fund], schwellen: Schwellen
) -> _Lage | None:
    lesungen = {f.kennung: _lesung(f) for f in davor + neue}
    zahl_davor = Counter(lesungen[f.kennung] for f in davor)
    zahl_neu = Counter(lesungen[f.kennung] for f in neue)
    einmalig = {l for l in zahl_neu if l and zahl_neu[l] == 1 and zahl_davor[l] == 1}
    bisher = ausschnitt.rechts - ausschnitt.links  # Maßstab des Fotos davor
    grenze = 1 + schwellen.massstab_abweichung_hoechstens

    davor, neue = sorted(davor, key=_ort), sorted(neue, key=_ort)
    lagen: dict[frozenset, _Lage] = {}
    # Was schon dran war: Bei vielen gleichen Titeln führen fast alle Anker zu denselben Paaren
    geprueft: set = set()
    for a in davor:
        for b in neue:
            if lesungen[a.kennung] is None or lesungen[a.kennung] != lesungen[b.kennung]:
                continue
            if a.links == a.rechts or b.links == b.rechts:
                continue
            massstab = (a.rechts - a.links) / (b.rechts - b.links)
            if not bisher / grenze <= massstab <= bisher * grenze:
                continue
            versatz = _mitte(a) - massstab * _mitte(b)
            if (grob := (round(massstab, 9), round(versatz, 9))) in geprueft:
                continue
            geprueft.add(grob)
            paare = _paare(davor, neue, massstab, versatz, schwellen)
            if len(paare) > 1:  # mit allen Paaren genauer als aus einem Rücken
                vorige = frozenset((x.kennung, y.kennung) for x, y in paare)
                if vorige in geprueft:
                    continue
                if genauer := _ausgleich(paare, lesungen):
                    # Das Weitere hängt nur noch an diesen Paaren, nicht am Anker
                    geprueft.add(vorige)
                    massstab, versatz = genauer
                    paare = _paare(davor, neue, massstab, versatz, schwellen)
            if not paare or not bisher / grenze <= massstab <= bisher * grenze:
                continue
            lage = _bewerten(davor, ausschnitt, neue, massstab, versatz, paare, lesungen, einmalig)
            if lage.punkte > 0:
                lagen.setdefault(lage.paare, lage)
                # Ohne einmaligen Titel entscheiden schon zwei widerspruchsfreie Lagen
                if not einmalig and sum(not l.widersprueche for l in lagen.values()) > 1:
                    return None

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


def _ort(fund: Fund) -> tuple[float, float, str]:
    return fund.links, fund.rechts, fund.kennung


def _paare(davor, neue, massstab, versatz, schwellen) -> list[tuple[Fund, Fund]]:
    """Rücken, die bei dieser Lage aufeinander liegen. `neue` ist nach links geordnet."""
    anfaenge = [massstab * b.links + versatz for b in neue]
    breiteste = massstab * max(b.rechts - b.links for b in neue)
    kandidaten = []
    for a in davor:
        # Nur was in Reichweite beginnt, kann sich überlappen
        von = bisect_left(anfaenge, a.links - breiteste)
        for i in range(von, bisect_left(anfaenge, a.rechts)):
            b = neue[i]
            anteil = ueberlappung(a.links, a.rechts, anfaenge[i], massstab * b.rechts + versatz)
            if anteil >= schwellen.ueberlappung_mindestens and baende_vertraeglich(a, b):
                kandidaten.append((-anteil, a.kennung, b.kennung, a, b))
    paare, vergeben = [], set()
    for _, ka, kb, a, b in sorted(kandidaten, key=lambda k: k[:3]):
        if ("a", ka) not in vergeben and ("b", kb) not in vergeben:
            vergeben |= {("a", ka), ("b", kb)}
            paare.append((a, b))
    return paare


def _ausgleich(paare, lesungen) -> tuple[float, float] | None:
    """Ausgleichsgerade durch die Mitten der gleich gelesenen Paare."""
    punkte = [(_mitte(b), _mitte(a)) for a, b in paare
              if lesungen[a.kennung] and lesungen[a.kennung] == lesungen[b.kennung]]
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


def _bewerten(davor, ausschnitt, neue, massstab, versatz, paare, lesungen, einmalig) -> _Lage:
    gelesen = [(lesungen[a.kennung], lesungen[b.kennung]) for a, b in paare]
    gleich = sum(1 for a, b in gelesen if a and a == b)
    widersprueche = sum(1 for a, b in gelesen if a and b and a != b)
    # Ein Rücken, den beide Fotos zeigen müssten, aber nur eines hat, spricht dagegen
    links = max(ausschnitt.links, versatz)
    rechts = min(ausschnitt.rechts, versatz + massstab)
    gepaart = {a.kennung for a, _ in paare} | {b.kennung for _, b in paare}
    allein = sum(
        1 for f in davor
        if f.kennung not in gepaart and links <= f.links and f.rechts <= rechts
    ) + sum(
        1 for f in neue
        if f.kennung not in gepaart
        and links <= massstab * f.links + versatz and massstab * f.rechts + versatz <= rechts
    )
    return _Lage(
        massstab, versatz,
        frozenset((a.kennung, b.kennung) for a, b in paare),
        punkte=gleich - widersprueche - allein,
        widersprueche=widersprueche,
        anker=any(a == b and a in einmalig for a, b in gelesen),
    )
