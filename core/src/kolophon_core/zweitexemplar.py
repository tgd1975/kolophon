"""Ein gesperrtes Buch, das noch einmal im Bestand steht (contracts/, „Zweites Exemplar“).

Vor allem ein Scan am Regal mit falschem Standort legt ein vorgemerktes Buch ein zweites Mal an.
Gleich ist, was dieselbe ISBN hat; mit eigener gescannter ISBN auch, was nach Titel und Autor
dasselbe ist. Ist das eine gesperrt, sperren diese Gründe auch das andere, bis ein Mensch
entscheidet. Ist das eine noch nicht geprüft, wartet das andere.
"""
from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import datetime

from .besondere import Art, Grund
from .buch import Buch
from .sperre import Sperrangaben, gesperrt
from .vergleich import suchformen, vergleichsform

REGEL = "zweitexemplar"


@dataclass(frozen=True)
class Regalbuch:
    """Ein Exemplar, wie es laut Bestand im Regal steht."""

    buch: Buch
    isbns: frozenset[str]  # die geltende, die gescannte und die einer von Hand widerlegten Ausgabe
    angaben: Sperrangaben  # mit allen Gründen
    kasten: str
    boden: str | None
    zeit: datetime  # der jüngsten Eingabe
    pruefung_offen: bool = False  # nicht geprüft und kein Hindernis: Es kommt noch etwas
    # Eigene gescannte ISBN oder vom Scan am Regal angelegt: Nur dann zählen Titel und Autor,
    # sonst sperrte ein Band einer Ausgabe alle anderen
    vom_scan: bool = False


def zweitexemplar_gruende(
    buecher: Mapping[str, Regalbuch], gleich: Collection[tuple[str, str]] = (),
    getrennt: Collection[tuple[str, str]] = (),
) -> dict[str, tuple[Grund, ...]]:
    """Die neuen Gründe je Exemplar. `buecher`: eine Sammlung. `gleich`: Paare, die beim
    Umstellen für die Sperre als das gleiche Buch zählen. `getrennt`: `(neue, alte Hälfte)`
    getrennter Paare. Die Gründe der alten gehen an die neue, wie immer über sie entschieden ist:
    Als entschieden wurde, waren beide ein Buch."""
    # Ohne die Gründe von hier: Sonst sperrten sich zwei gleiche Bücher gegenseitig
    gesperrte = [
        n for n, b in buecher.items()
        if gesperrt(replace(b.angaben, gruende=_eigene(b), zurueckgestellt=False))]
    ergebnis: dict[str, list[Grund]] = defaultdict(list)
    for kennung, anderes, beleg in _mit_paaren(buecher, gesperrte, gleich):
        neu, alt = buecher[kennung], buecher[anderes]
        if not _nur_von(alt, kennung):
            ergebnis[kennung] += _gruende_zu(neu, anderes, alt, beleg)
    for kennung, anderes in sorted(getrennt):
        if kennung in buecher and anderes in buecher and _eigene(buecher[anderes]):
            ergebnis[kennung] += _gruende_zu(
                buecher[kennung], anderes, buecher[anderes], "Vorher als ein Buch geführt")
    return {
        n: tuple({g.ausloeser: g for g in gruende}.values()) for n, gruende in ergebnis.items()}


def nur_von_menschen(bisher: Mapping[str, Collection[Grund]]) -> dict[str, tuple[Grund, ...]]:
    """Ohne die Zeilen, die Regeln und KI früher in `besondere` geschrieben haben.

    Es bleiben die von Hand und die eines zweiten Exemplars, deren Art ein Mensch genannt hat:
    `unbestimmt` nannten Regeln und KI nie, jede andere zählt, wenn sie beim Gegenstück von Hand steht.

    Kann wegfallen, sobald die Pipeline jeden Bestand einmal gelaufen ist und keine ältere Sicherung
    mehr einzuspielen ist.
    """
    von_hand = {(n, g.art) for n, gruende in bisher.items() for g in gruende if g.quelle == "hand"}

    def bleibt(g: Grund) -> bool:
        return g.quelle == "hand" or _von_hier(g) and (
            g.art == Art.UNBESTIMMT or (g.ausloeser.split("/", 2)[2], g.art) in von_hand)

    return {n: tuple(filter(bleibt, gruende)) for n, gruende in bisher.items()}


def wartende_zweitexemplare(
    buecher: Mapping[str, Regalbuch], gleich: Collection[tuple[str, str]] = ()
) -> set[str]:
    """Die noch nicht als geprüft gelten, weil zu einem gleichen Buch die Prüfung aussteht.

    Gefragt ist nur der eigene Prüfstand des anderen, nie, ob es selbst wartet.
    """
    offene = [n for n, b in buecher.items() if b.pruefung_offen]
    return {kennung for kennung, _, _ in _mit_paaren(buecher, offene, gleich)}


def dasselbe_werk(a: Buch, b: Buch) -> bool:
    """Gleicher Titel und Autor, wie oben beschrieben, für ein einzelnes Paar."""
    sprachen = {a.sprache, b.sprache, None}
    return _dasselbe_werk(a, _formen(a, sprachen), b, _formen(b, sprachen))


def autor_bekannt(buch: Buch) -> bool:
    """Ein Autor nur aus Initialen gilt als unbekannt."""
    return bool(_formen(buch, {None}).namen)


def _von_hier(grund: Grund) -> bool:
    return grund.quelle == "regel" and grund.ausloeser.split("/")[1:2] == [REGEL]


def _eigene(b: Regalbuch) -> tuple[Grund, ...]:
    return tuple(g for g in b.angaben.gruende if not _von_hier(g))


def _nur_von(b: Regalbuch, kennung: str) -> bool:
    """Ohne eigenen Grund und von `kennung` gesperrt: Das geht nicht dorthin zurück."""
    return not _eigene(b) and any(
        _von_hier(g) and g.ausloeser.endswith(f"/{kennung}") for g in b.angaben.gruende)


def _gruende_zu(neu: Regalbuch, kennung: str, alt: Regalbuch, beleg: str) -> Iterable[Grund]:
    ort = f"Kasten {alt.kasten}" + (f", Boden {alt.boden}" if alt.boden else "")
    titel = f": „{alt.buch.titel}“" if alt.buch.titel else ""
    text = f"Wegen eines gesperrten gleichen Buchs, laut Bestand in {ort}{titel}"
    for art in sorted({g.art for g in _eigene(alt)} or {Art.UNBESTIMMT}):
        yield Grund(art, max(neu.zeit, alt.zeit), "regel", f"{art}/{REGEL}/{kennung}",
                    text, beleg, 1.0)


@dataclass(frozen=True)
class _Formen:
    """Die Vergleichsformen eines Buchs, einmal gerechnet."""

    titel: Mapping[str | None, frozenset[str]]  # je Sprache, deren Artikel wegfällt
    haupttitel: Mapping[str | None, frozenset[str]]  # ohne Untertitel; leer, wenn es keinen gibt
    namen: frozenset[str]  # Wörter aller Autoren; Initialen sagen nichts

    def alle(self) -> set[str]:
        return set().union(*self.titel.values(), *self.haupttitel.values())


def _formen(buch: Buch, sprachen: Collection[str | None]) -> _Formen:
    # In jeder Sprache des Bestands: Kennt nur eine Seite die Sprache, fiele sonst nur dort
    # der Artikel weg
    titel = buch.titel or ""
    haupt, doppelpunkt, _ = titel.partition(":")
    return _Formen(
        {s: suchformen(titel, s) for s in sprachen},
        {s: suchformen(haupt, s) if doppelpunkt else frozenset() for s in sprachen},
        frozenset(
            wort for autor in buch.autoren for form in suchformen(autor)
            for wort in form.split() if len(wort) > 1),
    )


def _mit_paaren(
    buecher: Mapping[str, Regalbuch], andere: Collection[str],
    gleich: Collection[tuple[str, str]],
) -> Iterator[tuple[str, str, str]]:
    """`_gleiche`, dazu die ausdrücklich genannten Paare, jedes nur einmal."""
    gefunden = set()
    for kennung, anderes, beleg in _gleiche(buecher, andere):
        gefunden.add((kennung, anderes))
        yield kennung, anderes, beleg
    andere = set(andere)
    for paar in sorted({tuple(sorted(p)) for p in gleich}):
        for kennung, anderes in (paar, paar[::-1]):
            if (kennung != anderes and kennung in buecher and anderes in andere
                    and (kennung, anderes) not in gefunden):
                yield kennung, anderes, "Vielleicht dasselbe Buch"


def _gleiche(
    buecher: Mapping[str, Regalbuch], andere: Collection[str]
) -> Iterator[tuple[str, str, str]]:
    """`(Exemplar, eines aus andere, Beleg)` je gleiches Paar.

    Nachgeschlagen nach ISBN und Titelform, damit nicht jedes mit jedem verglichen wird.
    """
    if not andere:
        return
    sprachen = {b.buch.sprache for b in buecher.values()} | {None}
    formen: dict[str, _Formen] = {}

    def form(n: str) -> _Formen:
        if n not in formen:
            formen[n] = _formen(buecher[n].buch, sprachen)
        return formen[n]

    je_isbn: dict[str, set[str]] = defaultdict(set)
    je_titel: dict[str, set[str]] = defaultdict(set)
    for n in andere:
        for isbn in buecher[n].isbns:
            je_isbn[isbn].add(n)
        for titel in form(n).alle():
            je_titel[titel].add(n)

    for kennung, b in buecher.items():
        nach_isbn = set().union(*(je_isbn.get(isbn, ()) for isbn in b.isbns))
        nach_titel = set().union(
            *(je_titel.get(titel, ()) for titel in form(kennung).alle())) if b.vom_scan else set()
        for anderes in sorted((nach_isbn | nach_titel) - {kennung}):
            if anderes in nach_isbn:
                yield kennung, anderes, f"Gleiche ISBN: {min(b.isbns & buecher[anderes].isbns)}"
            elif _dasselbe_werk(
                    b.buch, form(kennung), buecher[anderes].buch, form(anderes)):
                yield kennung, anderes, "Gleicher Titel und Autor"


def _dasselbe_werk(a: Buch, fa: _Formen, b: Buch, fb: _Formen) -> bool:
    """Ohne Titel nie. Ein unbekannter Autor widerspricht nicht: lieber einmal zu viel fragen."""
    if not (a.titel and b.titel) or _andere_baende(a, b):
        return False
    sprachen = (a.sprache, b.sprache)
    titel_a, titel_b, haupt_a, haupt_b = (
        frozenset().union(*(formen[s] for s in sprachen))
        for formen in (fa.titel, fb.titel, fa.haupttitel, fb.haupttitel))
    # Ein Untertitel auf einer Seite zählt nicht; zwei verschiedene sind zwei Bücher
    if not (titel_a & titel_b or titel_a & haupt_b or haupt_a & titel_b):
        return False
    return not (fa.namen and fb.namen) or bool(fa.namen & fb.namen)


def _andere_baende(a: Buch, b: Buch) -> bool:
    """Verschiedene Nummern derselben Reihe. Die einer Verlagsreihe sagt sonst nichts, und „I“
    und „1“ entscheidet ein Mensch."""
    if not (a.reihe and b.reihe and a.band and b.band):
        return False
    if vergleichsform(a.reihe) != vergleichsform(b.reihe):
        return False
    x, y = vergleichsform(a.band), vergleichsform(b.band)
    return x.isdecimal() and y.isdecimal() and int(x) != int(y)
