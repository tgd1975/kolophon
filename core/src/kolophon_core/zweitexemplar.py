"""Ein Scan am Regal mit falschem Standort legt ein Buch ein zweites Mal an (contracts/,
„Zweites Exemplar“).

War das erste gesperrt, sperren diese Gründe auch das zweite, bis ein Mensch entscheidet. Ist das
erste noch nicht geprüft, wartet das zweite.
"""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from functools import lru_cache

from .besondere import Art, Grund
from .buch import Buch
from .sperre import Sperrangaben, gesperrt
from .vergleich import suchformen, vergleichsform
from .vormerkung import Entscheidungsart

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
    pruefung_offen: bool = False  # nicht geprüft und kein Hindernis: Es kommt noch etwas


def wartende_zweitexemplare(buecher: Mapping[str, Regalbuch], vom_scan: Iterable[str]) -> set[str]:
    """Scan-Exemplare, die noch nicht als geprüft gelten: Zu einem gleichen Buch steht die Prüfung aus."""
    offen = {n: b for n, b in buecher.items() if b.pruefung_offen and not _freigegeben(b.angaben)}
    return {
        kennung for kennung in vom_scan
        # Nur wer selbst geprüft ist, wartet: So warten nie zwei aufeinander
        if buecher[kennung].angaben.geprueft
        and any(n != kennung and _beleg(buecher[kennung], alt) for n, alt in offen.items())
    }


def _freigegeben(angaben: Sperrangaben) -> bool:
    entscheidung = angaben.entscheidung
    return (entscheidung is not None and entscheidung.art == Entscheidungsart.DOCH_VERKAUFEN
            and not gesperrt(angaben))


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


def _beleg(a: Regalbuch, b: Regalbuch) -> str | None:
    """Woran zwei Exemplare dasselbe Buch sind, oder None."""
    if gleiche := a.isbns & b.isbns:
        return f"Gleiche ISBN: {min(gleiche)}"
    return "Gleicher Titel und Autor" if _dasselbe_werk(a.buch, b.buch) else None


def _gruende_zu(neu: Regalbuch, kennung: str, alt: Regalbuch) -> Iterable[Grund]:
    if not (beleg := _beleg(neu, alt)):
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
