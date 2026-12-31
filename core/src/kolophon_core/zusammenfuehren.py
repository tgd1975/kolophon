"""Funde aus überlappenden Fotos zu Buchrücken zusammenführen, nach Position.

Zwei Funde desselben Fotos sind immer zwei Bücher. So bleiben Doppelexemplare und
mehrbändige Werke erhalten, egal wie gleich ihre Titel sind.
"""
import math
from collections.abc import Iterable
from itertools import combinations
from statistics import median

from .funde import Erkennung, Fund, Ruecken, eindeutig
from .geometrie import ueberlappung
from .schwellen import Schwellen
from .vergleich import sprachkuerzel, vergleichsform


def zusammenfuehren(funde: Iterable[Fund], schwellen: Schwellen) -> tuple[Ruecken, ...]:
    """Buchrücken eines Bodens von links nach rechts."""
    alle = eindeutig(funde)
    mindestens = schwellen.ueberlappung_mindestens
    paare = []
    for a, b in combinations(alle, 2):
        if a.foto != b.foto:
            anteil = ueberlappung(a.links, a.rechts, b.links, b.rechts)
            # Die Überlappung zuerst: Sie ist billiger als der Vergleich der Bände
            if anteil >= mindestens and baende_vertraeglich(a, b):
                paare.append((-anteil, a.kennung, b.kennung))

    gruppe = {f.kennung: [f] for f in alle}
    # Die besten Paare zuerst; eine Gruppe wächst nur, wenn alle zueinander passen
    for _, a, b in sorted(paare):
        eine, andere = gruppe[a], gruppe[b]
        if eine is andere or not _passen(eine + andere, mindestens):
            continue
        eine.extend(andere)
        for fund in andere:
            gruppe[fund.kennung] = eine

    gruppen = {id(g): g for g in gruppe.values()}.values()
    ruecken = (_ruecken(g, schwellen) for g in gruppen)
    return tuple(sorted(ruecken, key=lambda r: (r.links + r.rechts, r.kennung)))


def erkennung_nach_katalog(
    ruecken: Ruecken, eindeutiger_treffer: bool, schwellen: Schwellen
) -> Erkennung:
    """Ein eindeutiger Katalogtreffer ersetzt die zweite Lesung, nie einen Widerspruch."""
    gelesen = ruecken.titel is not None and not ruecken.widerspruch
    if eindeutiger_treffer and gelesen and ruecken.sicherheit >= schwellen.sicher_ab_sicherheit:
        return Erkennung.SICHER
    return ruecken.erkennung


def baende_vertraeglich(a: Fund, b: Fund) -> bool:
    """Zwei verschieden gelesene Bandnummern sind nie derselbe Rücken."""
    return not (a.band and b.band) or vergleichsform(a.band) == vergleichsform(b.band)


def _passen(funde: list[Fund], mindestens: float) -> bool:
    if len({f.foto for f in funde}) < len(funde):
        return False
    if len({vergleichsform(f.band) for f in funde if f.band}) > 1:
        return False
    links, rechts = median(f.links for f in funde), median(f.rechts for f in funde)
    return all(ueberlappung(f.links, f.rechts, links, rechts) >= mindestens for f in funde)


def _ruecken(funde: list[Fund], schwellen: Schwellen) -> Ruecken:
    funde = sorted(funde, key=lambda f: f.kennung)
    sprache = sprachkuerzel(_einig(funde, "sprache", sprachkuerzel)[0]) or None
    titel, stuetzen, verschiedene_titel = _einig(funde, "titel", lambda t: vergleichsform(t, sprache))
    autor, _, verschiedene_autoren = _einig(funde, "autor", vergleichsform)
    band = _einig(funde, "band", vergleichsform)[0]
    sicherheit = 0.0
    if titel is not None:
        # Übereinstimmende Lesungen erhöhen die Sicherheit, abweichende senken sie
        zweifel = math.prod(1 - f.sicherheit for f in stuetzen)
        sicherheit = (1 - zweifel) * len(stuetzen) / sum(1 for f in funde if f.titel)
    widerspruch = verschiedene_titel or verschiedene_autoren
    if not any(f.titel or f.autor for f in funde):
        erkennung = Erkennung.UNLESBAR
    # Die Selbsteinschätzung einer einzelnen Lesung reicht bis zum Pilot nie
    elif not widerspruch and len(stuetzen) >= 2 and sicherheit >= schwellen.sicher_ab_sicherheit:
        erkennung = Erkennung.SICHER
    else:
        erkennung = Erkennung.UNSICHER
    return Ruecken(
        kennung=funde[0].kennung,
        links=median(f.links for f in funde),
        rechts=median(f.rechts for f in funde),
        funde=tuple(f.kennung for f in funde),
        titel=titel,
        autor=autor,
        band=band,
        sprache=sprache,
        sicherheit=sicherheit,
        widerspruch=widerspruch,
        verlag=_einig(funde, "verlag", vergleichsform)[0],
        schrift=_einig(funde, "schrift", str.lower)[0],
        erkennung=erkennung,
    )


def _einig(funde: list[Fund], feld: str, form) -> tuple[str | None, list[Fund], bool]:
    """Häufigster Wert, seine Funde und ob es abweichende gab.

    Bei Gleichstand in Zahl und Sicherheit bleibt der Wert leer.
    """
    je_form: dict[str, list[Fund]] = {}
    for fund in funde:
        if wert := getattr(fund, feld):
            je_form.setdefault(form(wert) or wert, []).append(fund)
    if not je_form:
        return None, [], False
    rang = {f: (len(g), max(x.sicherheit for x in g)) for f, g in je_form.items()}
    beste = [f for f in je_form if rang[f] == max(rang.values())]
    if len(beste) > 1:
        return None, [], True
    gruppe = je_form[beste[0]]
    wert = min(gruppe, key=lambda f: (-f.sicherheit, getattr(f, feld)))
    return getattr(wert, feld), gruppe, len(je_form) > 1
