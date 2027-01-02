"""Schärfe: einmal sorgfältig einstellen, merken, danach nie mehr suchen. Den Abstand gleicht die Hand aus.

Eingestellt wird auf das, was nahe vor der Kamera ist, mit oder ohne Strichcode: erst grob, dann rund um
die beste Stufe zweimal fein, einmal abwärts und einmal aufwärts, damit ein träges Objektiv oder eines
mit Spiel auffällt. Stimmen zwei feine Runden überein, steht der Wert und ist gemerkt. Sonst, etwa bei
einem Buch in der Hand, gilt er vorläufig und wird erst gemerkt, sobald damit wirklich eine ISBN oder
die Nummer eines Hefts gelesen wurde.
"""
from collections import deque
from collections.abc import Callable
from itertools import combinations

import cv2
import numpy as np

_RUNDEN = 3  # so viele feine Runden höchstens; zwei davon müssen zusammenpassen


def feinheit(grau: np.ndarray, bereich: tuple[float, float], konfig) -> np.ndarray:
    """Schärfe je Feld (3 × 4) in der Bildmitte; Felder mit Lichtfleck zählen nicht.

    `bereich`: Anteil von Breite und Höhe, der zählt.
    """
    h, b = grau.shape
    oben, links = round(h * (1 - bereich[1]) / 2), round(b * (1 - bereich[0]) / 2)
    mitte = grau[oben:h - oben, links:b - links]
    kanten = cv2.Laplacian(cv2.GaussianBlur(mitte, (0, 0), 2), cv2.CV_64F) ** 2
    felder = cv2.resize(kanten, (4, 3), interpolation=cv2.INTER_AREA)
    hell = cv2.resize((mitte > konfig["fleck_helligkeit"]).astype(np.float64), (4, 3),
                      interpolation=cv2.INTER_AREA)
    return np.where(hell > konfig["fleck_anteil"], np.nan, felder)


class Schaerfe:
    def __init__(self, quelle, konfig, bereich: tuple[float, float], gemerkt: int | None,
                 merke: Callable[[int], None]):
        self._quelle, self._konfig, self._bereich, self._merke = quelle, konfig, bereich, merke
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
        self._messungen: list[tuple[int, bool]] = []  # je feine Runde: bester Wert, und ob am Rand
        self._runde(self._grob, None)

    def _runde(self, stufen: list[int], felder: list[int] | None) -> None:
        self._stufen, self._felder = stufen, felder
        self._stufe, self._seit, self._werte = 0, None, [[] for _ in stufen]
        self._stelle(stufen[0])

    def schritt(self, grau: np.ndarray, gelesen: object | None, jetzt: float) -> None:
        """Je Bild einmal. `gelesen`: die ISBN oder das Kennzeichen eines Hefts aus diesem Bild."""
        if not self.vorlaeufig:
            return
        if self._seit is None:
            self._seit = jetzt
            return
        vergangen = jetzt - self._seit
        if not self.sucht:
            if gelesen:
                self.vorlaeufig = False
                self._merke(self.wert)
            elif vergangen > self._konfig["probe_sekunden"]:
                self.neu()
            return
        je_stufe, werte = self._konfig["je_stufe_sekunden"], self._werte[self._stufe]
        if vergangen > je_stufe / 2:
            werte.append(feinheit(grau, self._bereich, self._konfig))
        if vergangen < je_stufe or len(werte) < self._konfig["bilder_je_stufe"]:
            return
        self._stufe, self._seit = self._stufe + 1, jetzt
        if self._stufe < len(self._stufen):
            self._stelle(self._stufen[self._stufe])
        else:
            self._auswerten(jetzt)

    def _auswerten(self, jetzt: float) -> None:
        """Nach der groben Runde folgen die feinen."""
        kurven = np.array([np.median(w, axis=0) for w in self._werte]).reshape(len(self._stufen), -1).T
        if self._felder is None:
            self._waehle_felder(kurven)
        else:
            self._fein_fertig(kurven, jetzt)

    def _waehle_felder(self, kurven: np.ndarray) -> None:
        """Wo in der groben Runde etwas Nahes war, wird fein gemessen. Nichts Nahes da: von vorn."""
        nah = {}  # Feld: Stufe, bei der es am schärfsten ist
        for n, kurve in enumerate(kurven):
            # Steigt es bis zum fernen Ende an, ist es Hintergrund
            if not np.isnan(kurve).any() and kurve.argmax() < len(kurve) - 1 \
                    and kurve.max() > self._konfig["nah_faktor"] * np.median(kurve):
                nah[n] = int(kurve.argmax())
        if not nah:
            self.neu()
            return
        vorn = min(nah.values())  # das Nächste im Bild ist das Buch
        felder = [n for n, stufe in nah.items() if stufe <= vorn + self._konfig["nah_stufen"]]
        stufe = max({nah[n] for n in felder}, key=lambda x: sum(kurven[n][x] for n in felder))
        self._runde([max(0, self._stufen[stufe] + d) for d in self._konfig["fein"]], felder)

    def _fein_fertig(self, kurven: np.ndarray, jetzt: float) -> None:
        self._messungen.append(self._scheitel(kurven))
        einig = self._einig()
        if einig is None and len(self._messungen) < _RUNDEN:
            self._runde(self._stufen[::-1], self._felder)  # dieselben Stufen, andersherum
            return
        self.sucht, self._seit = False, jetzt
        if einig is None:  # vorläufig: die mittlere aller Messungen
            self._stelle(round(float(np.median([wert for wert, _ in self._messungen]))))
        else:
            self.vorlaeufig = False
            self._stelle(einig)
            self._merke(einig)

    def _scheitel(self, kurven: np.ndarray) -> tuple[int, bool]:
        """Der schärfste Wert einer feinen Runde, und ob er am Rand liegt: Dann ist es kein Gipfel."""
        # Ein Feld, in dem zwischendurch ein Lichtfleck lag, verböge die Summe
        ganz = [n for n in self._felder if not np.isnan(kurven[n]).any()]
        summe = np.nansum(kurven[ganz or self._felder], axis=0)
        n = int(summe.argmax())
        beste = self._stufen[n]
        if not 0 < n < len(summe) - 1:
            return beste, True
        a, m, c = summe[n - 1:n + 2]  # Scheitel zwischen den Stufen
        if kruemmung := a - 2 * m + c:
            beste += round(0.5 * (a - c) / kruemmung * (self._stufen[n + 1] - self._stufen[n]))
        return beste, False

    def _einig(self) -> int | None:
        """Die Mitte der zwei Messungen, die am nächsten beisammen liegen, wenn nah genug."""
        gipfel = [wert for wert, am_rand in self._messungen if not am_rand]
        if len(gipfel) < 2:
            return None
        a, b = min(combinations(gipfel, 2), key=lambda paar: abs(paar[0] - paar[1]))
        return round((a + b) / 2) if abs(a - b) <= self._konfig["einig_hoechstens"] else None

    def zurueck(self) -> None:
        self._quelle.set(cv2.CAP_PROP_AUTOFOCUS, 1)


class Unschaerfen:
    """Die letzten Bücher der Zeitmessung: Waren alle unscharf, sagt `rat`, was helfen kann."""

    def __init__(self, konfig):
        self._grenze = konfig["messung"]["unscharf"]
        self._letzte = deque(maxlen=konfig["schaerfe"]["hinweis_buecher"])
        self.rat = ""

    def buch(self, zeile: dict) -> None:
        """`zeile`: was die Zeitmessung zu einem Buch schreibt. Unscharf heißt: unter der Grenze, und
        gar nicht gelesen oder deswegen langsam."""
        self._letzte.append(zeile["schaerfe"] is not None and zeile["schaerfe"] < self._grenze
                            and (zeile["ergebnis"] == "nichts" or "unscharf" in zeile["gruende"]))
        alle = len(self._letzte) == self._letzte.maxlen and all(self._letzte)
        self.rat = "Öfter unscharf – „Neu scharfstellen“ kann helfen" if alle else ""

    def vergiss(self) -> None:
        """Nach dem Neueinstellen zählt es von vorn."""
        self._letzte.clear()
        self.rat = ""
