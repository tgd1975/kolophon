"""Ob vor der Kamera noch dasselbe Buch liegt: im Vergleich mit dem Bild, an dem zuletzt eine Nummer stand.

Verschieben ändert die Farben kaum, ein anderes Buch meist schon. Zwei Bücher, die gleich aussehen,
etwa zwei weiße Impressumseiten, lassen sich so nicht unterscheiden.
"""
import numpy as np

_NIE = float("-inf")


def form(winzig: np.ndarray) -> np.ndarray:
    """Ohne die Gesamthelligkeit: Die Kamera regelt nach jedem Buch nach."""
    grau = winzig.mean(axis=2)
    return grau / max(float(grau.mean()), 1.0)


def farben(winzig: np.ndarray) -> np.ndarray:
    """Anteil je Farbe, egal wo im Bild: bleibt fast gleich, wenn dasselbe Buch verschoben wird."""
    stufen = np.clip((winzig / max(float(winzig.mean()), 1.0) * 3).astype(int), 0, 7)
    zahl = np.bincount((stufen @ (64, 8, 1)).ravel(), minlength=512)
    return zahl / zahl.sum()


def abstand(a: np.ndarray, b: np.ndarray) -> float:
    return float(abs(a - b).mean())


def gleiche_farben(a: np.ndarray | None, b: np.ndarray | None, grenze: float) -> bool:
    return a is not None and b is not None and float(np.minimum(a, b).sum()) >= grenze


class Buchwechsel:
    def __init__(self, konfig):
        """`konfig`: das ganze serienscan.toml. Die Schwellen sind die der Zeitmessung."""
        self._k, self._leere = konfig["messung"], konfig["lesen"]["leere_lesungen"]
        self._form = self._farben = None  # das Bild mit der letzten Nummer
        self._um = self._seit = _NIE  # von wann es ist; seit wann dieses Buch liegt
        self._leer = 0

    def veraltet(self, um: float) -> bool:
        """Eine Lesung, deren Bild noch das vorige Buch zeigt."""
        return um < self._seit

    def nummer(self, um: float, bewegt: float, winzig: np.ndarray) -> bool:
        """An diesem Bild stand eine Nummer. True: Es ist ein anderes Buch als bei der letzten."""
        if um < self._um:
            return False
        self._leer = 0
        neu = farben(winzig)
        anderes = (self._farben is not None and bewegt > self._um
                   and not gleiche_farben(neu, self._farben, self._k["gleiche_farben"]))
        self._form, self._farben, self._um = form(winzig), neu, um
        if anderes:
            self._seit = um
        return anderes

    def nichts(self, um: float, bewegt: float, winzig: np.ndarray) -> bool:
        """An diesem Bild stand keine Nummer. True: Das Buch ist weg. Nur, wenn es mehrmals so war und das
        Bild deutlich anders aussieht: Am liegenden Buch sieht die Texterkennung auch einmal nichts."""
        if self._farben is None or bewegt <= self._um:
            return False
        self._leer += 1
        if self._leer < self._leere or (
                abstand(form(winzig), self._form) <= self._k["belegt"]
                and gleiche_farben(farben(winzig), self._farben, self._k["gleiche_farben"])):
            return False
        self._form = self._farben = None
        self._seit, self._leer = um, 0
        return True
