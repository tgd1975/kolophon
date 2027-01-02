"""Funde aus überlappenden Fotos zu Buchrücken zusammenführen, nach Position.

Zwei Funde desselben Fotos sind immer zwei Bücher. So bleiben Doppelexemplare und
mehrbändige Werke erhalten, egal wie gleich ihre Titel sind.

Ein Fund am Bildrand kann ein Anschnitt sein. Gegen einen ganzen Fund zählt dann, wie viel des
Anschnitts auf ihm liegt, und was auf dem Anschnitt steht, bestätigt nur, es widerspricht nie.
Verfehlt ein Anschnitt so jeden ganzen Rücken, zählt seine Lage neben dem Nachbarn im selben Foto.
"""
import math
from collections.abc import Iterable
from dataclasses import replace
from itertools import combinations
from statistics import median

from .anschnitt import freier_teil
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

    gruppen = _anschnitte_anschliessen(list({id(g): g for g in gruppe.values()}.values()), schwellen)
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
        if _kein_breiterer(teil, ganz, schwellen):
            schnitt = min(teil.rechts, ganz.rechts) - max(teil.links, ganz.links)
            return max(0.0, schnitt) / (teil.rechts - teil.links)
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
    if len({vergleichsform(f.band) for f in _ganze(funde) if f.band}) > 1:
        return False
    mitte = _mitte(funde)
    return all(deckung(f, mitte, schwellen) >= schwellen.ueberlappung_mindestens for f in funde)


def _mitte(funde: list[Fund]) -> Fund:
    """Ein Fund dort, wo der Rücken nach seinen ganzen Funden steht."""
    ganze = _ganze(funde)
    return replace(
        ganze[0], links=median(f.links for f in ganze), rechts=median(f.rechts for f in ganze))


def _anschnitte_anschliessen(gruppen: list[list[Fund]], schwellen: Schwellen) -> list[list[Fund]]:
    """Was nur aus Anschnitten besteht, sucht sein ganzes Buch neben den Nachbarn noch einmal."""
    ganze = sorted((g for g in gruppen if not all(f.angeschnitten for f in g)),
                   key=lambda g: min(f.kennung for f in g))
    nur_anschnitte = sorted((g for g in gruppen if all(f.angeschnitten for f in g)),
                            key=lambda g: min(f.kennung for f in g))
    mitten = [_mitte(g) for g in ganze]  # Anschnitte verschieben sie nicht
    nachbarn: dict[str, list[tuple[Fund, tuple[float, float] | None]]] = {}
    for gruppe in ganze:
        for f in gruppe:
            if not f.angeschnitten:
                nachbarn.setdefault(f.foto, []).append((f, _ohne_foto(gruppe, f.foto)))

    offen = []
    for gruppe in nur_anschnitte:
        teile = [(f, freier_teil(f, nachbarn.get(f.foto, ()))) for f in gruppe]
        fotos = {f.foto for f in gruppe}
        passende = []
        for i, (ziel, mitte) in enumerate(zip(ganze, mitten)):
            if fotos & {f.foto for f in ziel}:
                continue
            anteile = [_deckung_neben(f, teil, mitte, schwellen) for f, teil in teile]
            if min(anteile) >= schwellen.ueberlappung_mindestens:
                passende.append((-sum(anteile), i))
        if passende:
            ganze[min(passende)[1]].extend(gruppe)
        else:
            offen.append(gruppe)
    return ganze + offen


def _ohne_foto(gruppe: list[Fund], foto: str) -> tuple[float, float] | None:
    """Wo der Rücken nach den anderen Fotos steht; None, wenn ihn keines davon ganz zeigt."""
    andere = [f for f in gruppe if not f.angeschnitten and f.foto != foto]
    if not andere:
        return None
    mitte = _mitte(andere)
    return mitte.links, mitte.rechts


def _deckung_neben(
    anschnitt: Fund, teil: tuple[float, float] | None, ganz: Fund, schwellen: Schwellen
) -> float:
    """Wie `deckung`, auch an der Lage, die der Nachbar dem Anschnitt gibt."""
    direkt = deckung(anschnitt, ganz, schwellen)
    if teil is None or not _kein_breiterer(anschnitt, ganz, schwellen):
        return direkt
    links, rechts = teil
    return max(direkt, (min(rechts, ganz.rechts) - max(links, ganz.links)) / (rechts - links))


def _kein_breiterer(teil: Fund, ganz: Fund, schwellen: Schwellen) -> bool:
    """Breiter als das Ganze (bis auf den Maßstab) ist kein Anschnitt davon."""
    grenze = (ganz.rechts - ganz.links) * (1 + schwellen.massstab_abweichung_hoechstens)
    return 0 < teil.rechts - teil.links <= grenze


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
