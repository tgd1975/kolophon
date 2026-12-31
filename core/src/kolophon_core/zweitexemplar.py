"""Ein Scan am Regal mit falschem Standort legt ein Buch ein zweites Mal an (contracts/,
„Zweites Exemplar“).

War das erste gesperrt, sperren diese Gründe auch das zweite, bis ein Mensch entscheidet.
"""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from functools import lru_cache

from .besondere import Art, Grund
from .buch import Buch
from .sperre import Sperrangaben, gesperrt
from .vergleich import suchformen, vergleichsform

REGEL = "zweitexemplar"


@dataclass(frozen=True)
class Regalbuch:
    """Ein Exemplar, wie es laut Bestand im Regal steht."""

    buch: Buch
    isbns: frozenset[str]  # die geltende und die gescannte
    angaben: Sperrangaben  # mit allen Gründen
    kasten: str
    boden: str | None
    zeit: datetime  # der jüngsten Eingabe


def zweitexemplar_gruende(
    buecher: Mapping[str, Regalbuch], vom_scan: Iterable[str]
) -> dict[str, tuple[Grund, ...]]:
    """Die Gründe je Exemplar, das ein Scan am Regal angelegt hat. `buecher`: eine Sammlung."""
    # Ohne die Gründe von hier: Sonst sperrten sich zwei Scans desselben Buchs gegenseitig
    gegenstuecke = {
        n: b for n, b in buecher.items()
        if gesperrt(replace(b.angaben, gruende=_eigene(b)))
    }
    ergebnis = {}
    for kennung in vom_scan:
        neu = buecher[kennung]
        gruende = tuple(
            grund for n, alt in gegenstuecke.items()
            if n != kennung and not _nur_von(alt, kennung)
            for grund in _gruende_zu(neu, n, alt))
        if gruende:
            ergebnis[kennung] = gruende
    return ergebnis


def _von_hier(grund: Grund) -> bool:
    return grund.quelle == "regel" and grund.ausloeser.split("/")[1:2] == [REGEL]


def _eigene(b: Regalbuch) -> tuple[Grund, ...]:
    return tuple(g for g in b.angaben.gruende if not _von_hier(g))


def _nur_von(b: Regalbuch, kennung: str) -> bool:
    """Ohne eigenen Grund und von `kennung` gesperrt: Das geht nicht dorthin zurück."""
    return not _eigene(b) and any(
        _von_hier(g) and g.ausloeser.endswith(f"/{kennung}") for g in b.angaben.gruende)


def _gruende_zu(neu: Regalbuch, kennung: str, alt: Regalbuch) -> Iterable[Grund]:
    if gleiche := neu.isbns & alt.isbns:
        beleg = f"Gleiche ISBN: {min(gleiche)}"
    elif _dasselbe_werk(neu.buch, alt.buch):
        beleg = "Gleicher Titel und Autor"
    else:
        return
    ort = f"Kasten {alt.kasten}" + (f", Boden {alt.boden}" if alt.boden else "")
    titel = f": „{alt.buch.titel}“" if alt.buch.titel else ""
    text = f"Gleiches Buch ist gesperrt, laut Bestand in {ort}{titel}"
    for art in sorted({g.art for g in _eigene(alt)} or {Art.UNBESTIMMT}):
        yield Grund(art, max(neu.zeit, alt.zeit), "regel", f"{art}/{REGEL}/{kennung}",
                    text, beleg, 1.0)


def _dasselbe_werk(a: Buch, b: Buch) -> bool:
    """Ohne Titel nie. Ein unbekannter Autor widerspricht nicht: lieber einmal zu viel fragen."""
    if not (a.titel and b.titel):
        return False
    # Zwei verschiedene Nummern sind zwei Bände; „I“ und „1“ entscheidet ein Mensch
    baende = {vergleichsform(x.band) for x in (a, b) if x.band}
    if len(baende) > 1 and all(band.isdigit() for band in baende):
        return False
    sprachen = (a.sprache, b.sprache)
    if not _titelformen(a.titel, sprachen) & _titelformen(b.titel, sprachen):
        return False
    return not (a.autoren and b.autoren) or bool(_namen(a.autoren) & _namen(b.autoren))


@lru_cache(maxsize=4096)  # je Titel einmal, nicht je Paar
def _titelformen(titel: str, sprachen: tuple) -> frozenset[str]:
    # Mit beiden Sprachen: Kennt nur eine Seite die Sprache, fiele sonst nur dort der Artikel weg
    return frozenset().union(*(suchformen(titel, s) for s in sprachen))


@lru_cache(maxsize=4096)
def _namen(autoren: tuple[str, ...]) -> frozenset[frozenset[str]]:
    """Die Wörter je Name: „Kafka, Franz“ ist „Franz Kafka“."""
    return frozenset(
        frozenset(form.split()) for autor in autoren for form in suchformen(autor))
