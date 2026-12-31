"""Was auf Fotos eines Regalbodens gesehen wurde und was daraus wird."""
from dataclasses import dataclass
from enum import StrEnum


class Erkennung(StrEnum):
    SICHER = "sicher"  # gilt ohne Bestätigung
    UNSICHER = "unsicher"
    UNLESBAR = "unlesbar"  # weder Titel noch Autor


@dataclass(frozen=True)
class Fund:
    """Eine Lesung eines Buchrückens in einem Foto.

    `links` und `rechts` sind Positionen entlang des Bodens. Für das Zusammenführen müssen
    alle Funde dieselbe Skala haben; vor `ausrichten` sind es Anteile der Bildbreite (0 bis 1).
    Was nicht lesbar war, bleibt None.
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

    def __post_init__(self):
        # Breite null liefert das Modell selten; so ein Fund passt zu keinem anderen
        if self.links > self.rechts:
            raise ValueError(f"Fund {self.kennung}: links liegt rechts von rechts")
        if not 0 <= self.sicherheit <= 1:
            raise ValueError(f"Fund {self.kennung}: sicherheit muss zwischen 0 und 1 liegen")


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
