"""Anschluss für die eigenen Daten des Servers: Sammlungen, Schlüssel, Aufnahmen, Ereignisse.

Wer etwas anlegt, das es schon gibt, bekommt das Gespeicherte zurück. So zählt eine
wiederholte Anfrage einmal, auch wenn zwei gleichzeitig kommen.
"""
from collections.abc import Collection
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol


def schema_name(sammlung: str) -> str:
    """Schema im Katalog und Ordner unter der Wurzel heißen gleich (contracts/)."""
    return sammlung.replace("-", "_")


@dataclass(frozen=True)
class Sammlung:
    kennung: str
    name: str
    zweck: str  # aufloesen, bibliothek


@dataclass(frozen=True)
class Schluessel:
    """Ohne den Klartext; vom Schlüssel ist nur der Hash gespeichert."""

    id: str
    sammlung: str
    name: str
    angelegt: str
    geraet: str | None = None
    gesperrt: bool = False


@dataclass(frozen=True)
class Aufnahme:
    aufnahme: str
    inhalt: dict  # wie angelegt
    abschluss: dict | None = None  # wie gesendet
    fertig: bool = False  # die Abschlussdatei liegt in der Ablage


@dataclass(frozen=True)
class Bild:
    bild: str
    aufnahme: str
    sha256: str
    endung: str


@dataclass(frozen=True)
class Ereignis:
    kennung: str
    inhalt: dict  # das Ereignis, unverändert
    empfangen: str


class DatenVorhanden(Exception):
    """Vor dieser Migration muss gesichert werden."""


class Speicher(Protocol):
    def migrationsstand(self) -> dict:
        """Nur lesend: {"offen": [...], "zu_neu": [...], "sammlungen": [...], "daten": bool}."""

    def ausstehende(self) -> list[str]:
        """Noch nicht angewendete Migrationen."""

    def migriere(self, nur_ohne_daten: bool = False) -> list[str]:
        """Mit `nur_ohne_daten` geschieht nichts, sondern `DatenVorhanden`, wenn eine Migration
        ansteht und Aufnahmen oder Ereignisse vorliegen: Dann ist vorher zu sichern."""

    def buendel(self) -> AbstractContextManager[None]:
        """Alle Zugriffe dieses Fadens darin teilen sich eine Verbindung. Jeder gilt sofort."""

    def sammlung_anlegen(self, sammlung: Sammlung) -> bool: ...
    def sammlung(self, kennung: str) -> Sammlung | None: ...
    def sammlungen(self) -> list[Sammlung]: ...

    def schluessel_anlegen(self, schluessel: Schluessel, hashwert: str) -> None: ...
    def schluessel_nach_hash(self, hashwert: str) -> Schluessel | None: ...
    def schluessel_liste(self, sammlung: str | None = None) -> list[Schluessel]: ...
    def schluessel_sperren(self, kennung: str) -> bool: ...
    def geraet_binden(self, kennung: str, geraet: str) -> str:
        """Bindet beim ersten Gebrauch und liefert das gebundene Gerät."""

    def aufnahme(self, sammlung: str, aufnahme: str) -> Aufnahme | None: ...
    def aufnahme_anlegen(self, sammlung: str, aufnahme: str, inhalt: dict) -> Aufnahme: ...
    def bild(self, sammlung: str, bild: str) -> Bild | None: ...
    def bilder(self, sammlung: str, aufnahme: str) -> list[Bild]:
        """Nach Bildkennung geordnet."""

    def bild_anlegen(self, sammlung: str, bild: Bild) -> Bild: ...
    def abschluss_vormerken(self, sammlung: str, aufnahme: str, abschluss: dict) -> Aufnahme: ...
    def abschluss_fertig(self, sammlung: str, aufnahme: str) -> None: ...
    def nachfotos(self, sammlung: str) -> list[tuple[str, str]]:
        """Aufnahmen zu einem erfassten Buch, deren Abschlussdatei liegt: `(aufnahme, exemplar)`,
        nach Aufnahme. Ohne Datei sähe die Pipeline sie nie, und ihr Buch bliebe ausgeblendet."""

    def ereignis(self, sammlung: str, kennung: str) -> Ereignis | None: ...
    def ereignis_anlegen(self, sammlung: str, ereignis: Ereignis) -> tuple[Ereignis, bool]:
        """Das Gespeicherte, und ob erst dieser Aufruf es angelegt hat."""
    def ereignisse(self, sammlung: str, arten: Collection[str]) -> list[Ereignis]: ...
