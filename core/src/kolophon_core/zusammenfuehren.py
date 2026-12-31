"""Funde aus überlappenden Fotos zu Buchrücken zusammenführen, nach Position.

Zwei Funde desselben Fotos sind immer zwei Bücher. So bleiben Doppelexemplare und
mehrbändige Werke erhalten, egal wie gleich ihre Titel sind.

Ein Fund am Bildrand kann ein Anschnitt sein. Gegen einen ganzen Fund zählt dann, wie viel des
Anschnitts auf ihm liegt, und was auf dem Anschnitt steht, bestätigt nur, es widerspricht nie.
"""
import math
from collections.abc import Iterable
from dataclasses import replace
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
            anteil = deckung(a, b, schwellen)
            # Die Überlappung zuerst: Sie ist billiger als der Vergleich der Bände
            if anteil >= mindestens and baende_vertraeglich(a, b):
                paare.append((a.angeschnitten or b.angeschnitten, -anteil, a.kennung, b.kennung))

    gruppe = {f.kennung: [f] for f in alle}
    # Die besten Paare zuerst; eine Gruppe wächst nur, wenn alle zueinander passen
    for _, _, a, b in sorted(paare):
        eine, andere = gruppe[a], gruppe[b]
        if eine is andere or not _passen(eine + andere, schwellen):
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


def deckung(a: Fund, b: Fund, schwellen: Schwellen) -> float:
    """Wie gut zwei Funde verschiedener Fotos auf gleicher Skala aufeinander liegen, 0 bis 1."""
    if a.angeschnitten != b.angeschnitten:
        teil, ganz = (a, b) if a.angeschnitten else (b, a)
        breite = teil.rechts - teil.links
        # Breiter als das Ganze (bis auf den Maßstab) ist kein Anschnitt davon
        grenze = (ganz.rechts - ganz.links) * (1 + schwellen.massstab_abweichung_hoechstens)
        if 0 < breite <= grenze:
            return max(0.0, min(teil.rechts, ganz.rechts) - max(teil.links, ganz.links)) / breite
    return ueberlappung(a.links, a.rechts, b.links, b.rechts)


def baende_vertraeglich(a: Fund, b: Fund) -> bool:
    """Zwei verschieden gelesene Bandnummern sind nie derselbe Rücken."""
    if a.angeschnitten != b.angeschnitten:
        return True
    return not (a.band and b.band) or vergleichsform(a.band) == vergleichsform(b.band)


def _ganze(funde: list[Fund]) -> list[Fund]:
    """Die ganz gesehenen Funde; gibt es keinen, alle."""
    return [f for f in funde if not f.angeschnitten] or funde


def _passen(funde: list[Fund], schwellen: Schwellen) -> bool:
    if len({f.foto for f in funde}) < len(funde):
        return False
    ganze = _ganze(funde)
    if len({vergleichsform(f.band) for f in ganze if f.band}) > 1:
        return False
    mitte = replace(
        ganze[0], links=median(f.links for f in ganze), rechts=median(f.rechts for f in ganze))
    return all(deckung(f, mitte, schwellen) >= schwellen.ueberlappung_mindestens for f in funde)


def _ruecken(funde: list[Fund], schwellen: Schwellen) -> Ruecken:
    funde = sorted(funde, key=lambda f: f.kennung)
    ganze = _ganze(funde)
    teile = [f for f in funde if f not in ganze]
    sprache = sprachkuerzel(_einig(ganze, "sprache", sprachkuerzel)[0]) or None
    form_des_titels = lambda t: vergleichsform(t, sprache)
    titel, stuetzen, verschiedene_titel = _einig(ganze, "titel", form_des_titels)
    autor, _, verschiedene_autoren = _einig(ganze, "autor", vergleichsform)
    band = _einig(ganze, "band", vergleichsform)[0]
    sicherheit = 0.0
    if titel is not None:
        # Übereinstimmende Lesungen erhöhen die Sicherheit, abweichende senken sie
        bestaetigt = [
            f for f in teile if f.titel and form_des_titels(f.titel) == form_des_titels(titel)]
        stuetzen = stuetzen + bestaetigt
        zweifel = math.prod(1 - f.sicherheit for f in stuetzen)
        sicherheit = (1 - zweifel) * len(stuetzen) / (
            sum(1 for f in ganze if f.titel) + len(bestaetigt))
    widerspruch = verschiedene_titel or verschiedene_autoren
    if not any(f.titel or f.autor for f in ganze):
        erkennung = Erkennung.UNLESBAR
    # Die Selbsteinschätzung einer einzelnen Lesung reicht bis zum Pilot nie
    elif not widerspruch and len(stuetzen) >= 2 and sicherheit >= schwellen.sicher_ab_sicherheit:
        erkennung = Erkennung.SICHER
    else:
        erkennung = Erkennung.UNSICHER
    return Ruecken(
        kennung=funde[0].kennung,
        links=median(f.links for f in ganze),
        rechts=median(f.rechts for f in ganze),
        funde=tuple(f.kennung for f in funde),
        titel=titel,
        autor=autor,
        band=band,
        sprache=sprache,
        sicherheit=sicherheit,
        widerspruch=widerspruch,
        verlag=_einig(ganze, "verlag", vergleichsform)[0],
        schrift=_einig(ganze, "schrift", str.lower)[0],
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
