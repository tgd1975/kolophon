"""Lücken eines Bodens: nicht fotografiert, oder fotografiert und nichts gefunden."""
from collections.abc import Iterable, Sequence
from statistics import median

from .funde import Ausschnitt, Luecke, Ruecken
from .schwellen import Schwellen


def luecken(
    ruecken: Sequence[Ruecken], ausschnitte: Iterable[Ausschnitt], schwellen: Schwellen
) -> tuple[Luecke, ...]:
    """Lücken von links nach rechts. Die Ränder des Bodens sind nicht bekannt."""
    fotografiert = _vereinigt((a.links, a.rechts) for a in ausschnitte)
    gefunden = [
        Luecke(vorher[1], nachher[0], "nicht_fotografiert")
        for vorher, nachher in zip(fotografiert, fotografiert[1:])
    ]
    if ruecken:
        ab = schwellen.luecke_ab_rueckenbreiten * median(r.rechts - r.links for r in ruecken)
        belegt = _vereinigt((r.links, r.rechts) for r in ruecken)
        for vorher, nachher in zip(belegt, belegt[1:]):
            links, rechts = vorher[1], nachher[0]
            # Was nicht fotografiert ist, wird nur einmal gemeldet
            gesehen = any(a <= links and rechts <= b for a, b in fotografiert)
            if gesehen and rechts - links >= ab:
                gefunden.append(Luecke(links, rechts, "ohne_fund"))
    return tuple(sorted(gefunden, key=lambda l: l.links))


def _vereinigt(abschnitte: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    ergebnis: list[tuple[float, float]] = []
    for links, rechts in sorted(abschnitte):
        if ergebnis and links <= ergebnis[-1][1]:
            ergebnis[-1] = (ergebnis[-1][0], max(ergebnis[-1][1], rechts))
        else:
            ergebnis.append((links, rechts))
    return ergebnis
