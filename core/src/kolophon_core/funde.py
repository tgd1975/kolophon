"""Was auf Fotos eines Regalbodens gesehen wurde und was daraus wird."""
import sys
from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import StrEnum

from .vergleich import lesbar

_TEXTE = ("titel", "autor", "band", "sprache", "verlag", "schrift")


class Erkennung(StrEnum):
    SICHER = "sicher"  # gilt ohne Bestätigung
    UNSICHER = "unsicher"
    UNLESBAR = "unlesbar"  # weder Titel noch Autor


@dataclass(frozen=True)
class Fund:
    """Eine Lesung eines Buchrückens in einem Foto.

    `links` und `rechts` sind Positionen entlang des Bodens. Für das Zusammenführen müssen
    alle Funde dieselbe Skala haben; vor `ausrichten` sind es Anteile der Bildbreite (0 bis 1).
    `oben` und `unten` sind Anteile der Bildhöhe und unterscheiden liegende Bücher im selben
    Bild. Was nicht lesbar war, bleibt None. Ungültige Zahlen oder Typen brechen nichts ab:
    Solche Funde sind nicht `gueltig` und werden beim Zusammenführen einzeln verworfen.
    """

    kennung: str
    foto: str
    links: float
    rechts: float
    titel: str | None = None
    autor: str | None = None
    band: str | None = None
    sprache: str | None = None
    sicherheit: float = 0.0
    verlag: str | None = None
    schrift: str | None = None  # ISO 15924
    oben: float = 0.0
    unten: float = 1.0
    angeschnitten: bool = False  # berührt den linken oder rechten Bildrand, siehe `am_rand`

    def __post_init__(self):
        for feld in _TEXTE:
            if isinstance(wert := getattr(self, feld), str):
                object.__setattr__(self, feld, lesbar(wert))

    @property
    def gueltig(self) -> bool:
        zahlen = (self.links, self.rechts, self.oben, self.unten, self.sicherheit)
        # Vergleich statt math.isfinite: Das läuft bei riesigen ganzen Zahlen über
        if not all(isinstance(z, (int, float)) and abs(z) <= sys.float_info.max for z in zahlen):
            return False
        if not all(isinstance(getattr(self, f), str | None) for f in _TEXTE):
            return False
        # Breite null liefert das Modell selten; so ein Fund passt zu keinem anderen
        return self.links <= self.rechts and self.oben <= self.unten and 0 <= self.sicherheit <= 1


def am_rand(fund: Fund, bildrand_hoechstens: float) -> Fund:
    """Vermerkt, ob der Fund den Bildrand berührt. `links` und `rechts` sind Anteile des Bildes."""
    beruehrt = fund.links <= bildrand_hoechstens or fund.rechts >= 1 - bildrand_hoechstens
    return replace(fund, angeschnitten=beruehrt)


def eindeutig(funde: Iterable[Fund]) -> list[Fund]:
    """Die gültigen Funde, jede Kennung einmal, unabhängig von der Reihenfolge."""
    je_kennung: dict[str, Fund] = {}
    for fund in sorted((f for f in funde if f.gueltig), key=repr):
        je_kennung.setdefault(fund.kennung, fund)
    return sorted(je_kennung.values(), key=lambda f: f.kennung)


@dataclass(frozen=True)
class Ausschnitt:
    """Der Bereich des Bodens, den ein Foto zeigt."""

    foto: str
    links: float
    rechts: float


@dataclass(frozen=True)
class Ruecken:
    """Ein Buchrücken im Regal, aus allen Funden zusammengeführt."""

    kennung: str  # kleinste Kennung der Funde
    links: float
    rechts: float
    funde: tuple[str, ...]
    titel: str | None
    autor: str | None
    band: str | None
    sprache: str | None
    sicherheit: float  # für den Titel
    widerspruch: bool  # die Lesungen weichen voneinander ab
    verlag: str | None
    schrift: str | None
    erkennung: Erkennung


@dataclass(frozen=True)
class Luecke:
    links: float
    rechts: float
    art: str  # "nicht_fotografiert" oder "ohne_fund"
