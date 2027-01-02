"""Was beim Entscheiden „umgestellt oder doppelt“ hineingeht und herauskommt (contracts/,
„Umgestellt oder doppelt“, Tabelle `sichtungen`)."""
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from .buch import Buch
from .plaetze import Platz, Wohnungen
from .durchgang import Aufnahme

FRAGE, OFFEN = "frage:", "offen:"  # Platzhalter für Sichtungen, die noch zu keinem Buch gehören


class Wie(StrEnum):
    PLATZ = "platz"
    FACH = "fach"
    UMGESTELLT = "umgestellt"
    NEU = "neu"
    GENANNT = "genannt"
    ANTWORT = "antwort"
    FRAGE = "frage"


class Urteil(StrEnum):
    PASST = "passt"
    UNKLAR = "unklar"
    VERSCHIEDEN = "verschieden"


class Grund(StrEnum):
    MEHRERE_PASSEN = "mehrere_passen"
    WOHNUNG_UNBEKANNT = "wohnung_unbekannt"


@dataclass(frozen=True)
class Sichtung:
    """Ein Rücken je Regalaufnahme, eine Einzelaufnahme ohne `exemplar` oder ein Scan mit Standort."""

    kennung: str
    art: str  # "fund", "buch", "scan"
    zeit: datetime  # des Geräts
    platz: Platz
    neu: str  # Kennung, falls sie ein neues Exemplar wird
    buch: Buch
    gelesen: Buch | None = None  # nur vom Rücken; ohne Angabe wie `buch`
    aufnahme: str | None = None
    isbns: frozenset[str] = frozenset()
    fest: str | None = None  # gescannte oder von Hand genannte ISBN
    ruecken: str | None = None  # Rückenbild
    # Was die Lage der Bilder nennt: ein Exemplar, eine neue Gruppe oder eine offene Frage
    gruppe: str | None = None
    genannt: str | None = None  # Scan mit `exemplar`
    eigenes_buch: bool = False
    ganzer_kasten: bool = False  # Fund auf einer Aufnahme `art: kasten`
    rang: float = 0.0  # Lage im Fach der Aufnahme, von links

    @property
    def lesung(self) -> Buch:
        return self.gelesen or self.buch


@dataclass(frozen=True)
class Gesehen:
    """Eine Sichtung, die schon zu einem Exemplar gehört."""

    kennung: str
    zeit: datetime
    platz: Platz | None  # None: Sie ändert am Platz nichts
    art: str
    aufnahme: str | None = None
    ruecken: str | None = None
    rang: float = 0.0  # Lage im Fach der Aufnahme, von links


@dataclass
class Bestandsbuch:
    """Ein erfasstes Exemplar, soweit die Regeln es brauchen."""

    exemplar: str
    platz: Platz
    buch: Buch  # was gilt
    gelesen: Buch | None = None  # vom Rücken
    isbn: str | None = None  # die geltende
    isbns: frozenset[str] = frozenset()  # die geltende und die gescannte
    fest: str | None = None  # gescannt oder von Hand
    gescannt: bool = False  # hat einen gültigen Scan
    abgegeben: bool = False
    eingaben: bool = False  # ein Mensch hat etwas über das Buch gesagt
    gesperrt: bool = False
    gesehen: list[Gesehen] = field(default_factory=list)
    von_hand: datetime | None = None  # jüngster Standort von Hand

    @property
    def lesung(self) -> Buch:
        return self.gelesen or self.buch


@dataclass(frozen=True)
class Zeile:
    """Eine Zeile der Tabelle `sichtungen`."""

    sichtung: str
    zeitpunkt: datetime
    entscheidung: str
    exemplar: str | None = None
    frage: str | None = None
    zugeordnet_um: datetime | None = None
    umstellung: str | None = None
    umgestelltes_exemplar: str | None = None
    von: Platz | None = None
    nach: Platz | None = None
    vergleich: str | None = None
    ruecken_vorher: str | None = None
    ruecken_nachher: str | None = None
    gleich_fuer_sperre: tuple[str, ...] = ()


@dataclass(frozen=True)
class Frage:
    kennung: str
    sichtung: Sichtung
    grund: str
    kandidaten: tuple[str, ...]  # in Regalfolge


@dataclass(frozen=True)
class Umfeld:
    """Was außer dem Bestand zählt; die Aufrufe fragt nur, wer entscheiden darf."""

    wohnungen: Wohnungen
    aufnahmen: Mapping[str, Aufnahme]  # alle Regalaufnahmen
    durchgang: Mapping[str, int]
    # (Aufnahme, Fach) mit Unlesbarem oder gemeldeter Lücke: Sie belegen nicht, dass etwas fehlt
    ohne_beleg: frozenset[tuple[str, str]]
    # Älterer, dann neuerer Rücken; None: Die Antwort steht noch aus
    vergleiche: Callable[[str, str], str | None]
    wartet: Callable[[Sichtung], bool]  # Regel 12
    fragekennung: Callable[[str], str]  # aus der Sichtung
    umstellkennung: Callable[[str], str]  # aus der Sichtung
    trennkennung: Callable[[str], str]  # aus der Umstellung: das neue Exemplar
    zugeordnet_um: datetime | None
    aehnlich_ab: float


@dataclass
class Ergebnis:
    zeilen: dict[str, Zeile]
    zuordnung: dict[str, str]  # je Sichtung dieses Laufs: Exemplar, `FRAGE…` oder `OFFEN…`
    fragen: dict[str, Frage]
    wartend: dict[str, tuple[str, ...]]  # je `OFFEN…` die Kandidaten
