"""Ein Regalboden: aus seinen Fotos die Abschnitte mit Rücken und Lücken."""
from collections.abc import Sequence
from dataclasses import dataclass

from .ausrichtung import Foto, ausrichten
from .funde import Ausschnitt, Luecke, Ruecken
from .luecken import luecken
from .schwellen import Grenzen, Schwellen
from .zusammenfuehren import zusammenfuehren


@dataclass(frozen=True)
class BodenAbschnitt:
    """Fotos mit gesichertem Anschluss. Positionen auf der Skala des ersten Fotos."""

    ruecken: tuple[Ruecken, ...]  # von links nach rechts
    luecken: tuple[Luecke, ...]
    ausschnitte: tuple[Ausschnitt, ...]


@dataclass(frozen=True)
class Boden:
    abschnitte: tuple[BodenAbschnitt, ...]  # mehr als einer: Anschluss unsicher
    verworfen: tuple[str, ...]  # Kennungen ungültiger Funde


def lies_boden(fotos: Sequence[Foto], schwellen: Schwellen, grenzen: Grenzen) -> Boden:
    """`fotos` in Aufnahmereihenfolge."""
    abschnitte = []
    for abschnitt in ausrichten(fotos, schwellen, grenzen):
        ruecken = zusammenfuehren(abschnitt.funde, schwellen)
        abschnitte.append(BodenAbschnitt(
            ruecken, luecken(ruecken, abschnitt.ausschnitte, schwellen), abschnitt.ausschnitte
        ))
    verworfen = {str(f.kennung) for foto in fotos for f in foto.funde if not f.gueltig}
    return Boden(tuple(abschnitte), tuple(sorted(verworfen)))
