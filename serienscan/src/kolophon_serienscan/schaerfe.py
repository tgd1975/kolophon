"""Schärfe: einmal einstellen, merken, danach nie mehr suchen. Den Abstand gleicht die Hand aus.

Eingestellt wird auf das, was nahe vor der Kamera ist, mit oder ohne Strichcode. Gemerkt wird es,
sobald damit wirklich eine ISBN gelesen wurde.
"""
from collections.abc import Callable

import cv2
import numpy as np


def feinheit(grau: np.ndarray) -> np.ndarray:
    """Schärfe je Feld (3 × 4) in der Bildmitte; Felder mit Lichtfleck zählen nicht."""
    h, b = grau.shape
    mitte = grau[h // 8:h - h // 8, b // 8:b - b // 8]
    kanten = cv2.Laplacian(cv2.GaussianBlur(mitte, (0, 0), 2), cv2.CV_64F) ** 2
    felder = cv2.resize(kanten, (4, 3), interpolation=cv2.INTER_AREA)
    hell = cv2.resize((mitte > 250).astype(np.float64), (4, 3), interpolation=cv2.INTER_AREA)
    return np.where(hell > 0.01, np.nan, felder)


class Schaerfe:
    def __init__(self, quelle, konfig, gemerkt: int | None, merke: Callable[[int], None]):
        self._quelle, self._konfig, self._merke = quelle, konfig, merke
        self._grob = list(range(konfig["stufen_von"], konfig["stufen_bis"] - 1, -konfig["stufen_schritt"]))
        quelle.set(cv2.CAP_PROP_AUTOFOCUS, 0)
        self.sucht = self.vorlaeufig = gemerkt is None
        if gemerkt is None:
            self.neu()
        else:
            self._stelle(gemerkt)

    def _stelle(self, wert: int) -> None:
        self.wert = wert
        self._quelle.set(cv2.CAP_PROP_FOCUS, wert)

    def neu(self) -> None:
        self.sucht = self.vorlaeufig = True
        self._runde(self._grob, None)

    def _runde(self, stufen: list[int], felder: list[int] | None) -> None:
        self._stufen, self._felder = stufen, felder
        self._stufe, self._seit, self._werte = 0, None, [[] for _ in stufen]
        self._stelle(stufen[0])

    def schritt(self, grau: np.ndarray, isbn: str | None, jetzt: float) -> None:
        """Je Bild einmal. `isbn`: was mit diesem Bild gelesen wurde."""
        if not self.vorlaeufig:
            return
        if self._seit is None:
            self._seit = jetzt
            return
        vergangen = jetzt - self._seit
        if not self.sucht:
            if isbn:
                self.vorlaeufig = False
                self._merke(self.wert)
            elif vergangen > self._konfig["probe_sekunden"]:
                self.neu()
            return
        je_stufe = self._konfig["je_stufe_sekunden"]
        if vergangen > je_stufe / 2:
            self._werte[self._stufe].append(feinheit(grau))
        if vergangen < je_stufe or not self._werte[self._stufe]:
            return
        self._stufe, self._seit = self._stufe + 1, jetzt
        if self._stufe < len(self._stufen):
            self._stelle(self._stufen[self._stufe])
        else:
            self._auswerten(jetzt)

    def _auswerten(self, jetzt: float) -> None:
        """Nach der groben Runde folgt die feine, nach der feinen steht es. Nichts Nahes da: von vorn."""
        kurven = np.array([np.mean(w, axis=0) for w in self._werte]).reshape(len(self._stufen), -1).T
        if self._felder is not None:
            summe = np.nansum(kurven[self._felder], axis=0)
            self.sucht = False
            n = int(summe.argmax())
            beste = self._stufen[n]
            if 0 < n < len(summe) - 1:  # Scheitel zwischen den Stufen
                a, m, c = summe[n - 1:n + 2]
                if kruemmung := a - 2 * m + c:
                    beste += round(0.5 * (a - c) / kruemmung * (self._stufen[1] - self._stufen[0]))
            self._seit = jetzt
            self._stelle(beste)
            return
        nah = {}  # Feld: Stufe, bei der es am schärfsten ist
        for n, kurve in enumerate(kurven):
            # Steigt es bis zum fernen Ende an, ist es Hintergrund
            if not np.isnan(kurve).any() and kurve.argmax() < len(kurve) - 1 and kurve.max() > 1.4 * np.median(kurve):
                nah[n] = int(kurve.argmax())
        if not nah:
            self.neu()
            return
        vorn = min(nah.values())  # das Nächste im Bild ist das Buch
        felder = [n for n, stufe in nah.items() if stufe <= vorn + 1]
        stufe = max({nah[n] for n in felder}, key=lambda x: sum(kurven[n][x] for n in felder))
        self._runde([max(0, self._stufen[stufe] + d) for d in self._konfig["fein"]], felder)

    def zurueck(self) -> None:
        self._quelle.set(cv2.CAP_PROP_AUTOFOCUS, 1)
