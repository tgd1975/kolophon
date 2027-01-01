"""Ein ISBN-Scan am Regal nennt nur den Standort: Welches Buch ist gemeint?

Die Regel steht in contracts/ („Scan am Regal“). Lieber bleibt ein Scan offen, als dass er ein
Buch ein zweites Mal anlegt; eine getroffene Zuordnung bleibt.
"""
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Scan:
    ereignis: str
    zeitpunkt: datetime
    isbn: str
    standort: Mapping  # `kasten`, dazu `raum`, `boden`, `reihe`, `position`, soweit genannt


@dataclass(frozen=True)
class Scanbuch:
    """Ein Exemplar, wie es gilt: mit bestätigter Ausgabe, Korrekturen und geändertem Standort."""

    exemplar: str
    isbn: str | None
    gescannt: bool  # hat schon einen gültigen Scan
    standort: Mapping
    ausstehend: bool  # eine Katalogabfrage oder die Wahl der Ausgabe ist noch offen


def scans_zuordnen(
    scans: Iterable[Scan],
    buecher: Iterable[Scanbuch],
    wartend: Iterable[Mapping],
    bisher: Mapping[str, str],
    neue_kennung: Callable[[str], str],
) -> dict[str, str]:
    """Exemplar je Scan-Ereignis; fehlt eines, bleibt der Scan offen.

    `wartend`: die Standorte der noch nicht fertigen Aufnahmen. `bisher`: getroffene Zuordnungen.
    `neue_kennung` bildet die Kennung eines neuen Exemplars aus der des Ereignisses.
    """
    scans, buecher, wartend = list(scans), list(buecher), list(wartend)
    ergebnis = {s.ereignis: bisher[s.ereignis] for s in scans if s.ereignis in bisher}
    vergeben = set(ergebnis.values()) | {b.exemplar for b in buecher if b.gescannt}
    for scan in sorted(scans, key=lambda s: (s.zeitpunkt, s.ereignis)):
        if scan.ereignis in ergebnis:
            continue
        passend = sorted(
            (b for b in buecher
             if b.exemplar not in vergeben and b.isbn == scan.isbn and _am_ort(b.standort, scan.standort)),
            key=lambda b: (b.standort.get("reihe") or 0, b.standort.get("position") or 0, b.exemplar))
        if passend:
            ziel = passend[0].exemplar
        elif any(im_kasten(o, scan.standort) for o in wartend) or any(
            b.ausstehend and b.exemplar not in vergeben and im_kasten(b.standort, scan.standort)
            for b in buecher
        ):
            continue
        else:
            ziel = neue_kennung(scan.ereignis)
        ergebnis[scan.ereignis] = ziel
        vergeben.add(ziel)
    return ergebnis


def im_kasten(ort: Mapping, genannt: Mapping) -> bool:
    """Ein fehlender Raum passt zu jedem."""
    return ort.get("kasten") == genannt.get("kasten") and (
        not genannt.get("raum") or not ort.get("raum") or ort["raum"] == genannt["raum"])


def _am_ort(ort: Mapping, genannt: Mapping) -> bool:
    return im_kasten(ort, genannt) and all(
        genannt.get(feld) is None or ort.get(feld) == genannt[feld]
        for feld in ("boden", "reihe", "position"))
