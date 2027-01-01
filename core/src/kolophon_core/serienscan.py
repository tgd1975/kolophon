"""Serien-Scan: Eine ISBN wird vor die Kamera gehalten. Welches erfasste Buch des Kastens ist es?

Gefragt wird der Reihe nach die geltende ISBN, dann die möglichen Ausgaben, dann Titel und Autor
zur ISBN laut Katalog. Eindeutig ist nur genau ein Buch ohne Scan. Bei jeder anderen Lage entsteht
nichts von selbst, sondern eine Frage an den Menschen.
"""
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from .bandvergleich import anderer_band
from .buch import Buch
from .zweitexemplar import autor_bekannt, dasselbe_werk


@dataclass(frozen=True)
class Kastenbuch:
    """Ein erfasstes Exemplar des Kastens, soweit die Zuordnung es braucht."""

    exemplar: str
    standort: Mapping  # `kasten`, dazu `raum`, `boden`, `reihe`, `position`, soweit bekannt
    isbn: str | None = None  # die geltende
    gescannt: str | None = None  # die schon gescannte
    ausgaben: frozenset[str] = frozenset()  # ISBNs der möglichen Ausgaben
    titel: str | None = None  # gelesen oder bestätigt
    autoren: tuple[str, ...] = ()
    sprache: str | None = None
    reihe: str | None = None
    band: str | None = None
    bestaetigt: bool = False  # ein Mensch hat die Ausgabe bestimmt


class Art(StrEnum):
    EINDEUTIG = "eindeutig"
    SCHON_GESCANNT = "schon_gescannt"
    ZWEIFEL = "zweifel"


@dataclass(frozen=True)
class Zuordnung:
    art: Art
    exemplar: str | None = None  # das eine, oder das schon gescannte
    # Bücher ohne Scan, die in Frage kommen. Bei SCHON_GESCANNT: ein weiteres, das auch passt
    kandidaten: tuple[str, ...] = ()


def regalfolge(standort: Mapping, exemplar: str) -> tuple:
    """Boden, Reihe, Platz; Leeres zuerst, B2 vor B10."""
    boden = tuple(
        (0, int(teil), "") if teil.isdecimal() else (1, 0, teil)
        for teil in re.split(r"(\d+)", standort.get("boden") or "") if teil)
    return boden, standort.get("reihe") or 0, standort.get("position") or 0, exemplar


def waehlbar_fuer_heft(b: Kastenbuch) -> bool:
    """Ein Heft ohne ISBN gehört nur zu einem Buch, zu dem noch nichts Sicheres bekannt ist: weder
    ein Scan noch eine Ausgabe oder Angabe von Hand."""
    return b.gescannt is None and not b.bestaetigt


def zuordnen(
    isbn: str, buecher: Iterable[Kastenbuch], angaben: Iterable[Mapping] = ()
) -> Zuordnung:
    """`buecher`: die eines Kastens. `angaben`: was Kataloge zur ISBN nennen (`titel`, `autoren`,
    `sprache`, `reihe`, `band`, `bandzaehlung`, `teiltitel`), leer ohne Antwort."""
    buecher = sorted(buecher, key=lambda b: regalfolge(b.standort, b.exemplar))
    angaben = list(angaben)
    stufen = (
        ("isbn", [b for b in buecher if b.isbn == isbn]),
        ("ausgabe", [b for b in buecher if isbn in b.ausgaben]),
        ("titel", [b for b in buecher if any(gleiches_werk(b, a) for a in angaben)]),
    )
    if schon := [b for b in buecher if b.gescannt == isbn]:
        weitere = dict.fromkeys(
            b.exemplar for _, passende in stufen for b in passende if b.gescannt is None)
        return Zuordnung(Art.SCHON_GESCANNT, schon[0].exemplar, tuple(weitere))

    belegt = False  # Ein früher passendes Buch hat schon einen anderen Scan
    for stufe, passende in stufen:
        offen = [b for b in passende if b.gescannt is None]
        if offen:
            if len(offen) == 1 and not belegt and (
                    stufe != "titel" or _titel_genuegt(offen[0], isbn, angaben)):
                return Zuordnung(Art.EINDEUTIG, offen[0].exemplar)
            return Zuordnung(Art.ZWEIFEL, kandidaten=tuple(b.exemplar for b in offen))
        belegt = belegt or bool(passende)
    return Zuordnung(Art.ZWEIFEL)


def _als_buch(angabe: Mapping) -> Buch:
    return Buch(
        "", titel=angabe.get("titel"), autoren=tuple(angabe.get("autoren") or ()),
        sprache=angabe.get("sprache"), reihe=angabe.get("reihe"), band=angabe.get("band"))


def _als_gelesen(b: Kastenbuch) -> Buch:
    return Buch(
        b.exemplar, titel=b.titel, autoren=b.autoren, sprache=b.sprache, reihe=b.reihe, band=b.band)


def gleiches_werk(b: Kastenbuch, angabe: Mapping) -> bool:
    return dasselbe_werk(_als_gelesen(b), _als_buch(angabe)) and not anderer_band(b.titel, angabe)


def _autor_belegt(b: Kastenbuch, angaben: list[Mapping]) -> bool:
    """Ein fehlender Autor widerspricht zwar nicht, belegt aber auch nichts."""
    return autor_bekannt(_als_gelesen(b)) and any(
        autor_bekannt(_als_buch(a)) for a in angaben if gleiches_werk(b, a))


def _titel_genuegt(b: Kastenbuch, isbn: str, angaben: list[Mapping]) -> bool:
    """Nicht gegen eine Ausgabe, die ein Mensch bestimmt hat und die eine andere ISBN nennt."""
    widerspricht = b.bestaetigt and b.isbn is not None and b.isbn != isbn
    return not widerspricht and _autor_belegt(b, angaben)
