"""Alles, was die API braucht. Tests setzen hier Nachgestelltes ein."""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from .ablage import Ablage
from .einstellungen import Einstellungen
from .grenzen import Grenzen
from .speicher import Sammlung, Speicher
from .tabellen import Tabellen


class Pipeline(Protocol):
    def anstossen(self, sammlung: Sammlung) -> None:
        """Ein Lauf. Läuft schon einer, folgt genau ein weiterer."""

    def fuehre_aus(self, sammlung: Sammlung) -> bool:
        """Ein Lauf, auf den gewartet wird. True, wenn er gelungen ist."""


@dataclass
class Dienste:
    speicher: Speicher
    ablage: Ablage
    tabellen: Tabellen
    pipeline: Pipeline
    grenzen: Grenzen
    einstellungen: Einstellungen
    uhr: Callable[[], datetime] = lambda: datetime.now(UTC)
