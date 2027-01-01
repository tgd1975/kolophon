"""Misst bei jedem Buch die Zeit vom Auflegen bis zum Erkennen und hält fest, warum es gedauert hat.

Läuft beim Scannen immer mit und ändert daran nichts. Ob etwas daliegt, zeigt der Vergleich des
ganzen Bildes mit dem leeren Karton; einen Strichcode braucht es dafür nicht. Das leere Bild lernt
das Programm selbst, am Anfang und später neu, wenn es nicht mehr stimmt.
"""
import statistics
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone

import cv2
import numpy as np

from .aufdruck import Lesung
from .gruende import gruende


def bildguete(grau: np.ndarray) -> tuple[float, float, float]:
    """Schärfe, Anteil überstrahlter Bildpunkte und Helligkeit in der Bildmitte.

    Die Schärfe ist ein Verhältnis: Weichzeichnen nimmt einem scharfen Bild viele Kanten, einem
    unscharfen kaum welche (Wert um 1). Die Kanten allein hingen davon ab, wie viel Text da ist.
    """
    h, b = grau.shape
    mitte = grau[h // 8:h - h // 8, b // 8:b - b // 8]

    def kanten(bild: np.ndarray) -> float:
        k = abs(cv2.Laplacian(cv2.GaussianBlur(bild, (0, 0), 1.5), cv2.CV_32F))
        felder = cv2.resize(k, (16, 9), interpolation=cv2.INTER_AREA)
        return float(np.sort(felder, axis=None)[-4:].mean())  # die Stellen mit den meisten Kanten

    weich = kanten(cv2.GaussianBlur(mitte, (0, 0), 2))
    return kanten(mitte) / max(weich, 0.01), float((mitte > 250).mean()), float(mitte.mean())


@dataclass
class Blick:
    """Was der Leser über ein Kamerabild schon weiß."""

    winzig: np.ndarray  # stark verkleinert, BGR
    grau: np.ndarray
    bewegt: bool
    liegt: bool  # ein schon gezähltes Buch ist noch vor der Kamera
    sucht: bool  # das Objektiv sucht die Schärfe
    code_breite: float  # 0: kein Strichcode zu sehen
    code_isbn: str | None
    rechenzeit: float


@dataclass
class Auflage:
    """Ein Buch, solange es daliegt."""

    ab: float
    ohne_luecke: bool = False  # der Karton war davor nicht leer
    isbn: str | None = None
    heft: str | None = None  # „issn“ oder „reclam“
    art: str | None = None  # „strichcode“ oder „aufdruck“
    erkannt: float | None = None
    ruhig: float | None = None
    vorher: float = 0.0
    still: bool = False
    ruhezeit: float = 0.0
    sucht: float = 0.0
    bewegungen: int = 0
    nochmals: int = 0
    bildzeiten: list[float] = field(default_factory=list)
    breiten: list[float] = field(default_factory=list)
    guete: list[tuple[float, float, float]] = field(default_factory=list)
    guete_bei: float = float("-inf")
    lesungen: list[Lesung] = field(default_factory=list)

    @property
    def fertig(self) -> bool:
        return self.erkannt is not None

    def mittel(self, n: int) -> float | None:
        return statistics.median(g[n] for g in self.guete) if self.guete else None


class Messung:
    def __init__(self, konfig, schreibe: Callable[[dict], None]):
        """`konfig`: das ganze serienscan.toml; `schreibe` bekommt je Buch einen Eintrag."""
        self._k, self._konfig, self._schreibe = konfig["messung"], konfig, schreibe
        self._leer: np.ndarray | None = None
        self._anfang: list[np.ndarray] = []
        self._da: Auflage | None = None
        self._vorige: tuple[Auflage, float] | None = None  # samt Ende; noch offen, ob es dasselbe Buch ist
        self._seit_belegt = self._seit_frei = self._seit_anders = None
        self._erkannte_form: np.ndarray | None = None

    # Was der Leser meldet

    def bild(self, blick: Blick, lesungen: list[Lesung], jetzt: float) -> None:
        form = self._form(blick.winzig)
        if self._leer is None:
            self._lerne(form, blick.bewegt or blick.liegt)
            return
        abstand = self._abstand(form, self._leer)
        if self._da is None:
            self._warte(form, abstand, blick.bewegt, jetzt)
            if self._da is None:
                return
        # Eine Lesung gehört zu dem Buch, das auf ihrem Bild war, nicht zu dem, das jetzt daliegt
        self._da.lesungen += [z for z in lesungen if z.gegeben >= self._da.ab]
        if abstand < self._k["frei"]:
            self._seit_frei = jetzt if self._seit_frei is None else self._seit_frei
            if jetzt - self._seit_frei >= self._k["frei_sekunden"]:
                self._schliesse(self._seit_frei)
            return
        self._seit_frei = None
        if self._da.fertig:
            self._gewechselt(form, jetzt)
        elif self._dasselbe(blick.code_isbn):
            self._da, self._vorige = self._vorige[0], None
            self._erkannte_form, self._seit_anders = form, None
        else:
            self._beobachte(self._da, blick, jetzt)
            self._neues_leer(self._da, form, jetzt)

    def erkannt(self, isbn: str, art: str, jetzt: float) -> None:
        """Ein Buch wurde gezählt."""
        da = self._da
        if da and da.isbn == isbn:
            da.nochmals += 1
            return
        if da and da.isbn:  # ein sehr ähnliches nächstes Buch, der Wechsel war nicht zu sehen
            ab = jetzt if self._seit_anders is None else self._seit_anders
            self._schliesse(ab)
            self._oeffne(ab, ohne_luecke=True)
        elif da is None:
            # Es liegt ein Buch da, und das Bild gilt als leer: Dann stimmt das leere nicht
            self._vergiss_leer()
            return
        self._da.isbn, self._da.art, self._da.erkannt, self._da.heft = isbn, art, jetzt, None

    def heft(self, art: str, jetzt: float) -> None:
        """Ein Heft ohne ISBN wurde gemeldet."""
        if self._da and not self._da.fertig:
            self._da.heft, self._da.erkannt = art, jetzt

    def ende(self, jetzt: float) -> None:
        if self._da:
            self._schliesse(jetzt)

    # Leerer Karton

    @staticmethod
    def _form(winzig: np.ndarray) -> np.ndarray:
        """Ohne die Gesamthelligkeit: Die Kamera regelt nach jedem Buch nach."""
        grau = winzig.mean(axis=2)
        return grau / max(float(grau.mean()), 1.0)

    @staticmethod
    def _abstand(a: np.ndarray, b: np.ndarray) -> float:
        return float(abs(a - b).mean())

    def _lerne(self, form: np.ndarray, gestoert: bool) -> None:
        self._anfang = [] if gestoert else [*self._anfang, form]
        if len(self._anfang) >= self._k["leer_bilder"]:
            self._leer, self._anfang = np.mean(self._anfang, axis=0), []

    def _vergiss_leer(self) -> None:
        self._leer, self._anfang, self._da, self._vorige = None, [], None, None
        self._seit_belegt = self._seit_frei = self._seit_anders = self._erkannte_form = None

    def _neues_leer(self, da: Auflage, form: np.ndarray, jetzt: float) -> None:
        """Lange ruhig, und nichts daran ist lesbar: Das ist der leere Karton, nur anders als gelernt."""
        nichts = da.lesungen and all(z.befund == "kein_text" for z in da.lesungen) and not da.breiten
        if nichts and jetzt - da.ab >= self._k["leer_neu_sekunden"] and da.still:
            self._schliesse(jetzt)
            self._leer = form

    # Ein Buch kommt, liegt, geht

    def _warte(self, form: np.ndarray, abstand: float, bewegt: bool, jetzt: float) -> None:
        if abstand <= self._k["belegt"]:
            self._seit_belegt = None
            if abstand < self._k["frei"] and not bewegt:  # das Licht ändert sich langsam
                self._leer = 0.99 * self._leer + 0.01 * form
            return
        self._seit_belegt = jetzt if self._seit_belegt is None else self._seit_belegt
        if jetzt - self._seit_belegt >= self._k["belegt_sekunden"]:
            self._oeffne(self._seit_belegt)

    def _oeffne(self, ab: float, ohne_luecke: bool = False) -> None:
        self._da = Auflage(ab, ohne_luecke, vorher=ab)
        self._seit_belegt = self._seit_frei = self._seit_anders = self._erkannte_form = None

    def _beobachte(self, da: Auflage, blick: Blick, jetzt: float) -> None:
        seit = jetzt - da.vorher
        da.vorher = jetzt
        da.bildzeiten.append(blick.rechenzeit)
        if blick.sucht:
            da.sucht += seit
        if blick.code_breite:
            da.breiten.append(blick.code_breite)
        if blick.bewegt:
            da.bewegungen += da.still
        else:
            da.ruhezeit += seit
            da.ruhig = jetzt if da.ruhig is None else da.ruhig
            if jetzt - da.guete_bei >= self._k["guete_sekunden"]:
                da.guete_bei = jetzt
                da.guete.append(bildguete(blick.grau))
        da.still = not blick.bewegt

    def _gewechselt(self, form: np.ndarray, jetzt: float) -> None:
        """Anderes Bild, aber nicht leer: gleich das nächste Buch, oder dasselbe wurde verschoben."""
        if self._erkannte_form is None:
            self._erkannte_form = form
        if self._abstand(form, self._erkannte_form) <= self._k["belegt"]:
            self._seit_anders = None
            return
        self._seit_anders = jetzt if self._seit_anders is None else self._seit_anders
        if jetzt - self._seit_anders >= self._k["frei_sekunden"]:
            vorige = (self._da, self._seit_anders)
            self._schliesse_vorige()
            self._oeffne(self._seit_anders, ohne_luecke=True)
            self._vorige = vorige

    def _dasselbe(self, code_isbn: str | None) -> bool:
        if self._vorige is None or self._vorige[0].isbn is None:
            return False
        return self._vorige[0].isbn in (code_isbn, *(z.isbn for z in self._da.lesungen))

    def _schliesse_vorige(self) -> None:
        if self._vorige:
            (auflage, bis), self._vorige = self._vorige, None
            self._melde(auflage, bis)

    def _schliesse(self, bis: float) -> None:
        self._schliesse_vorige()
        da, self._da, self._seit_frei = self._da, None, None
        self._melde(da, bis)

    def _melde(self, da: Auflage, bis: float) -> None:
        if not da.fertig and (bis - da.ab < self._k["hand_sekunden"] or da.ruhig is None):
            return  # nur die Hand
        wartezeit = (da.erkannt if da.fertig else bis) - da.ab
        # Was nach dem Erkennen gelesen wurde, gehört nicht zur Wartezeit
        lesungen = [z for z in da.lesungen if z.ende <= (da.erkannt if da.fertig else bis)]
        mit_text = [z for z in lesungen if z.roh]
        rund = lambda t: None if t is None else round(max(0.0, t - da.ab), 2)
        guete = [None if (m := da.mittel(n)) is None else round(m, 3) for n in range(3)]
        self._schreibe({
            "zeit": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "ergebnis": "isbn" if da.isbn else "heft" if da.heft else "nichts",
            "isbn": da.isbn,
            "art": da.art or da.heft,
            "bis_erkannt": rund(da.erkannt),
            "lag": rund(bis),
            "gruende": gruende(da, lesungen, wartezeit, self._konfig),
            "bis_ruhig": rund(da.ruhig),
            "bis_erste_lesung": rund(lesungen[0].beginn) if lesungen else None,
            "bis_erster_text": rund(mit_text[0].ende) if mit_text else None,
            "lesungen": len(lesungen),
            "lesezeit": round(sum(z.ende - z.beginn for z in lesungen), 2),
            "befunde": [z.befund for z in lesungen],
            "scharfstellen": round(da.sucht, 1),
            "bewegungen": da.bewegungen,
            "bildzeit_ms": round(statistics.median(da.bildzeiten) * 1000) if da.bildzeiten else None,
            "code_breite": round(statistics.median(da.breiten)) if da.breiten else None,
            "schaerfe": guete[0], "lichtfleck": guete[1], "helligkeit": guete[2],
            "nochmals": da.nochmals,
            "ohne_luecke": da.ohne_luecke,
            "text": mit_text[-1].roh if mit_text else None,
        })
