"""Was die Schritte eines Laufs teilen."""
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .ablage import OrdnerAblage
from .kataloge import KatalogDienst
from .ki import KiDienst
from .konfiguration import Konfiguration
from .tabellen import Tabellen


@dataclass
class Kontext:
    sammlung: str
    zweck: str  # "aufloesen" oder "bibliothek"
    tabellen: Tabellen
    ablage: OrdnerAblage
    konfig: Konfiguration
    ki: KiDienst
    kataloge: KatalogDienst
    uhr: Callable
    gruende: dict[str, str] = field(default_factory=dict)  # je Bild: warum es in diesem Lauf wartet
    unlesbar: set[str] = field(default_factory=set)  # Bilder, die sich nicht öffnen lassen
    gedreht: dict[str, bytes | None] = field(default_factory=dict)  # je Ausschnitt, um 180 Grad
    ruecken_unlesbar: set[str] = field(default_factory=set)  # Rückenbilder, die da, aber kaputt sind
    abschluesse: list[dict] | None = None  # je Lauf einmal gelesen
    bestand: Any = None  # `bestand.Bestand`, je Lauf einmal
    beginn: datetime | None = None  # des Laufs, gemessen bevor er Ereignisse liest
    programm: str | None = None  # Commit, mit dem der Lauf begann

    def lies(self, datei: str) -> bytes | None:
        return self.ablage.lesen(self.sammlung, datei)

    def meldung(self, code: str) -> str:
        return self.konfig.pipeline["meldungen"][code]
