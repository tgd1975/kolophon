"""Misst bei jedem Buch die Zeit vom Auflegen bis zum Erkennen und hält fest, warum es gedauert hat.

Läuft beim Scannen immer mit und ändert daran nichts. Ob etwas daliegt, zeigt der Vergleich des
ganzen Bildes mit dem leeren Karton; einen Strichcode braucht es dafür nicht. Das leere Bild lernt
das Programm am Anfang. Stimmt es nicht, weil da schon ein Buch lag oder das Licht anders ist, fällt
das auf: Anders als ein Buch kehrt der leere Karton zwischen den Büchern wieder.
"""
import statistics
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import cv2
import numpy as np

from kolophon_core.hefte import Kennzeichen

from .aufdruck import Lesung
from .gruende import gruende


def bildguete(grau: np.ndarray, fleck: float = 250) -> tuple[float, float, float]:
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
    return kanten(mitte) / max(weich, 0.01), float((mitte > fleck).mean()), float(mitte.mean())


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
    mehrere: bool = False  # mehrere ISBN-Strichcodes im Bild


@dataclass
class Auflage:
    """Ein Buch, solange es daliegt, und danach, bis der Eintrag geschrieben ist."""

    ab: float
    ab_bekannt: bool = True  # False: das Auflegen war nicht zu sehen
    bis: float | None = None
    form: np.ndarray | None = None  # das ruhige Bild
    farben: np.ndarray | None = None
    ohne_luecke: bool = False  # der Karton war davor nicht leer
    isbn: str | None = None
    heft: Kennzeichen | None = None
    art: str | None = None  # „strichcode“, „aufdruck“ oder „auswahl“
    auswahl: frozenset[str] = frozenset()  # zwischen diesen ISBN wurde gefragt
    mehrere: bool = False  # mehrere Strichcodes zugleich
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

    @property
    def ist_buch(self) -> bool:
        """Es war etwas zu lesen; der leere Karton zeigt nie Text."""
        return self.fertig or bool(self.breiten) or any(z.befund != "kein_text" for z in self.lesungen)

    def mittel(self, n: int) -> float | None:
        return statistics.median(g[n] for g in self.guete) if self.guete else None


def _form(winzig: np.ndarray) -> np.ndarray:
    """Ohne die Gesamthelligkeit: Die Kamera regelt nach jedem Buch nach."""
    grau = winzig.mean(axis=2)
    return grau / max(float(grau.mean()), 1.0)


def _farben(winzig: np.ndarray) -> np.ndarray:
    """Anteil je Farbe, egal wo im Bild: bleibt fast gleich, wenn dasselbe Buch verschoben wird."""
    stufen = np.clip((winzig / max(float(winzig.mean()), 1.0) * 3).astype(int), 0, 7)
    zahl = np.bincount((stufen @ (64, 8, 1)).ravel(), minlength=512)
    return zahl / zahl.sum()


def _abstand(a: np.ndarray, b: np.ndarray) -> float:
    return float(abs(a - b).mean())


class Messung:
    def __init__(self, konfig, schreibe: Callable[[dict], None]):
        """`konfig`: das ganze serienscan.toml; `schreibe` bekommt je Buch einen Eintrag."""
        self._k, self._konfig, self._schreibe = konfig["messung"], konfig, schreibe
        self._leer: np.ndarray | None = None
        self._leer_gesehen = float("-inf")
        self._anfang: list[np.ndarray] = []
        self._abstand = 0.0  # des letzten Bildes vom leeren Karton
        self._da: Auflage | None = None
        # Weggenommen, aber noch nicht geschrieben: Die letzte Lesung kann noch kommen, und was
        # zweimal gleich aussieht, war der leere Karton
        self._offen: list[Auflage] = []
        self._zuletzt = self._still_seit = None
        self._seit_belegt = self._seit_frei = self._seit_anders = None

    def bild(self, blick: Blick, lesungen: list[Lesung], jetzt: float) -> None:
        self._zuletzt = jetzt
        self._still_seit = None if blick.bewegt else jetzt if self._still_seit is None else self._still_seit
        self._ordne_zu(lesungen)
        form = _form(blick.winzig)
        if self._leer is None:
            self._lerne(form, blick.bewegt or blick.liegt)
            return
        self._abstand = _abstand(form, self._leer)
        if self._da is None:
            self._warte(form, jetzt)
        elif self._abstand < self._k["frei"]:
            self._seit_frei = jetzt if self._seit_frei is None else self._seit_frei
            if jetzt - self._seit_frei >= self._k["frei_sekunden"]:
                self._schliesse(self._seit_frei)
        else:
            self._seit_frei = None
            self._verfolge(form, blick, jetzt)
        if self._da and not self._da.fertig and self._seit_frei is None:  # der leere Karton zählt nicht mit
            self._beobachte(self._da, blick, jetzt)
        self._schreibe_fertige(jetzt)

    def erkannt(self, isbn: str, art: str, jetzt: float) -> None:
        """Ein Buch wurde gezählt."""
        da = self._da
        if da and da.isbn == isbn:
            da.nochmals += 1
            return
        anderes = bool(da and (da.isbn or da.auswahl and isbn not in da.auswahl))
        if da := self._auflage_zu(anderes, jetzt):
            da.isbn, da.art, da.erkannt, da.heft = isbn, art, jetzt, None

    def auswahl(self, isbns: frozenset[str], jetzt: float) -> None:
        """Nach mehreren ISBN wurde gefragt: Das Buch ist gelesen, welche gilt, sagt ein Mensch."""
        da = self._da
        if da and (da.isbn in isbns or da.auswahl == isbns):
            return
        anderes = bool(da and (da.isbn or da.auswahl and not da.auswahl < isbns))
        if da := self._auflage_zu(anderes, jetzt):
            if not da.auswahl:
                da.art, da.erkannt, da.heft = "auswahl", jetzt, None
            da.auswahl = isbns

    def _auflage_zu(self, anderes: bool, jetzt: float) -> Auflage | None:
        """Das Buch, zu dem eine Meldung gehört; None, wenn die Messung keines führen kann."""
        if self._da is None:
            if self._leer is None:
                return None
            if self._seit_belegt is None and self._abstand < self._k["frei"]:
                # Es liegt ein Buch da, und das Bild gilt als leer: Dann stimmt das leere nicht
                self._leer, self._anfang = None, []
                return None
            self._oeffne(jetzt if self._seit_belegt is None else self._seit_belegt,
                         bekannt=self._seit_belegt is not None)
        elif anderes or self._seit_anders is not None:
            # Gleich das nächste Buch, gemeldet, bevor der Wechsel feststand; sieht es dem vorigen sehr
            # ähnlich, war er gar nicht zu sehen
            ab = jetzt if self._seit_anders is None else self._seit_anders
            bekannt = self._seit_anders is not None
            self._schliesse(ab)
            self._oeffne(ab, bekannt, ohne_luecke=True)
        return self._da

    def heft(self, kennzeichen: Kennzeichen, jetzt: float) -> None:
        """Ein Heft ohne ISBN wurde gemeldet."""
        if self._da and not self._da.fertig:
            self._da.heft, self._da.erkannt = kennzeichen, jetzt

    def ende(self) -> None:
        """Was noch daliegt, zählt bis zum letzten Bild, auch wenn die Kamera danach weg war."""
        if self._da:
            self._schliesse(self._zuletzt)
        for auflage in self._offen:
            self._melde(auflage)
        self._offen = []

    # Der leere Karton

    def _lerne(self, form: np.ndarray, gestoert: bool) -> None:
        self._anfang = [] if gestoert else [*self._anfang, form]
        if len(self._anfang) >= self._k["leer_bilder"]:
            self._leer, self._anfang = np.mean(self._anfang, axis=0), []

    def _kehrt_wieder(self, blick: Blick) -> None:
        """Sah es hier schon einmal so aus, mit einem gezählten Buch dazwischen und ohne dass das gelernte
        leere Bild je zu sehen war? Dann ist das der leere Karton und das gelernte Bild falsch. Auch ein
        Buch kann wiederkehren, etwa wenn die Hand weggeht oder es umgedreht wird: Dann war etwas zu
        lesen, oder es ist noch als gezählt bekannt."""
        da = self._da
        if blick.liegt or da.ist_buch:
            return
        for n, frueher in enumerate(self._offen[:-1]):
            if (not frueher.ist_buch and frueher.form is not None and frueher.ab > self._leer_gesehen
                    and any(a.fertig for a in self._offen[n + 1:])
                    and _abstand(frueher.form, da.form) < self._k["frei"]):
                self._leer, self._da = da.form, None
                self._offen = [a for a in self._offen
                               if a.ist_buch or a.form is None or _abstand(a.form, self._leer) >= self._k["frei"]]
                return

    # Ein Buch kommt, liegt, geht

    def _warte(self, form: np.ndarray, jetzt: float) -> None:
        if self._abstand <= self._k["belegt"]:
            self._seit_belegt = None
            if self._abstand < self._k["frei"]:
                self._leer_gesehen = jetzt
                if self._still_seit is not None:  # das Licht ändert sich langsam
                    self._leer = 0.99 * self._leer + 0.01 * form
            return
        self._seit_belegt = jetzt if self._seit_belegt is None else self._seit_belegt
        if jetzt - self._seit_belegt >= self._k["belegt_sekunden"]:
            self._oeffne(self._seit_belegt)

    def _oeffne(self, ab: float, bekannt: bool = True, ohne_luecke: bool = False) -> None:
        self._da = Auflage(ab, bekannt, ohne_luecke=ohne_luecke, vorher=ab)
        self._seit_belegt = self._seit_frei = self._seit_anders = None

    def _schliesse(self, bis: float) -> None:
        self._da.bis = bis
        self._offen.append(self._da)
        self._da = self._seit_frei = self._seit_anders = None

    def _verfolge(self, form: np.ndarray, blick: Blick, jetzt: float) -> None:
        """Liegt noch dasselbe da? Entschieden wird erst am ruhigen Bild, sonst zählte die Hand."""
        da, pause = self._da, self._k["frei_sekunden"]
        ruhig = self._still_seit is not None and jetzt - self._still_seit >= pause
        if da.form is None:
            if ruhig:
                da.form, da.farben = form, _farben(blick.winzig)
                self._vergleiche(blick)
            return
        if _abstand(form, da.form) <= self._k["belegt"]:
            self._seit_anders = None
            self._vergleiche(blick)
            return
        self._seit_anders = jetzt if self._seit_anders is None else self._seit_anders
        if not ruhig or jetzt - self._seit_anders < pause:
            return
        farben = _farben(blick.winzig)
        if self._gleiche_farben(farben, da.farben):  # nur verschoben
            da.form, da.farben, self._seit_anders = form, farben, None
            return
        ab = self._seit_anders
        self._schliesse(ab)
        self._oeffne(ab, ohne_luecke=True)
        self._da.form, self._da.farben = form, farben
        self._vergleiche(blick)

    def _gleiche_farben(self, a: np.ndarray | None, b: np.ndarray | None) -> bool:
        return a is not None and b is not None and float(np.minimum(a, b).sum()) >= self._k["gleiche_farben"]

    def _vergleiche(self, blick: Blick) -> None:
        """Ist das, was daliegt, wirklich neu? Mit dem, was davor war; bei jedem Bild, denn eine Lesung
        kann es auch später noch zeigen."""
        if self._offen and self._da.ohne_luecke:
            if n := self._doch_dasselbe(blick):
                self._verbinde(n)
            else:
                self._kehrt_wieder(blick)

    def _doch_dasselbe(self, blick: Blick) -> int:
        """So viele der letzten Einträge sind noch dieses Buch: Es wurde verschoben, oder die Hand lag
        ruhig im Bild und sah wie ein eigenes Buch aus."""
        da, vorige = self._da, self._offen[-1]
        if vorige.fertig:
            nummern = {da.isbn, blick.code_isbn, *(z.isbn for z in da.lesungen), *da.auswahl} - {None}
            return int(bool(({vorige.isbn} | vorige.auswahl) & nummern
                            or vorige.heft and vorige.heft in (da.heft, *(z.heft for z in da.lesungen))))
        if da.fertig and self._gleiche_farben(vorige.farben, da.farben):
            return 1  # gerückt und gleich gezählt, bevor das ruhige Bild da war
        davor = self._offen[-2] if len(self._offen) > 1 and vorige.ohne_luecke else None
        if (davor and davor.form is not None and vorige.bis - vorige.ab <= self._k["hand_ruht_sekunden"]
                and (davor.ist_buch or da.ist_buch) and self._gleiche_farben(davor.farben, da.farben)
                and not (davor.isbn and da.isbn and davor.isbn != da.isbn)
                and _abstand(davor.form, da.form) <= self._k["belegt"]):
            return 2  # nur die Hand dazwischen
        return 0

    def _verbinde(self, n: int) -> None:
        erste, *weitere = [*self._offen[-n:], self._da]
        del self._offen[-n:]
        for a in weitere:
            # Danach gehört nichts mehr zur Wartezeit, außer auf eine Frage folgt doch die eine ISBN
            if not erste.fertig or a.isbn and not erste.isbn:
                erste.isbn, erste.heft, erste.art, erste.erkannt = a.isbn, a.heft, a.art, a.erkannt
                erste.ruhig = a.ruhig if erste.ruhig is None else erste.ruhig
                erste.ruhezeit += a.ruhezeit
                erste.sucht += a.sucht
                erste.bewegungen += a.bewegungen
                erste.bildzeiten += a.bildzeiten
                erste.breiten += a.breiten
                erste.guete += a.guete
                erste.lesungen += a.lesungen
            erste.nochmals += a.nochmals
            erste.auswahl |= a.auswahl
            erste.mehrere |= a.mehrere
        letzte = weitere[-1]
        erste.bis, erste.form, erste.farben = None, letzte.form, letzte.farben
        erste.vorher, erste.still, erste.guete_bei = letzte.vorher, letzte.still, letzte.guete_bei
        self._da = erste

    def _ordne_zu(self, lesungen: list[Lesung]) -> None:
        """Eine Lesung gehört zu dem Buch auf ihrem Bild, nicht zu dem, das jetzt daliegt."""
        for z in lesungen:
            for auflage in (*([self._da] if self._da else []), *reversed(self._offen)):
                if auflage.ab <= z.gegeben and (auflage.bis is None or z.gegeben <= auflage.bis):
                    auflage.lesungen.append(z)
                    break

    def _beobachte(self, da: Auflage, blick: Blick, jetzt: float) -> None:
        seit = jetzt - da.vorher
        da.vorher = jetzt
        da.bildzeiten.append(blick.rechenzeit)
        da.mehrere |= blick.mehrere
        if blick.sucht:
            da.sucht += seit
        if blick.code_breite and self._seit_anders is None:  # sonst vielleicht schon vom nächsten Buch
            da.breiten.append(blick.code_breite)
        if blick.bewegt:
            da.bewegungen += da.still
        else:
            da.ruhezeit += seit
            da.ruhig = jetzt if da.ruhig is None else da.ruhig
            if jetzt - da.guete_bei >= self._k["guete_sekunden"]:
                da.guete_bei = jetzt
                da.guete.append(bildguete(blick.grau, self._konfig["schaerfe"]["fleck_helligkeit"]))
        da.still = not blick.bewegt

    # Schreiben

    def _schreibe_fertige(self, jetzt: float) -> None:
        while self._offen and (len(self._offen) > self._k["offen_hoechstens"] or (
                self._leer_gesehen > self._offen[0].ab and jetzt - self._offen[0].bis > self._k["nachlauf_sekunden"])):
            self._melde(self._offen.pop(0))

    def _melde(self, da: Auflage) -> None:
        nichts_gelesen = not da.breiten and not any(z.roh for z in da.lesungen)
        if not da.fertig and (da.ruhig is None or nichts_gelesen and da.bis - da.ab < self._k["hand_sekunden"]):
            return  # nur die Hand
        wartezeit = (da.erkannt if da.fertig else da.bis) - da.ab
        # Was nach dem Erkennen gelesen wurde, gehört nicht zur Wartezeit
        lesungen = [z for z in da.lesungen if not da.fertig or z.ende <= da.erkannt]
        mit_text = [z for z in lesungen if z.roh]
        rund = lambda t: None if t is None or not da.ab_bekannt else round(max(0.0, t - da.ab), 2)
        guete = [None if (m := da.mittel(n)) is None else round(m, 3) for n in range(3)]
        seit = self._zuletzt - da.ab
        self._schreibe({
            "zeit": (datetime.now().astimezone() - timedelta(seconds=seit)).isoformat(timespec="seconds"),
            "ergebnis": "isbn" if da.isbn else "auswahl" if da.auswahl else "heft" if da.heft else "nichts",
            "isbn": da.isbn,
            "art": da.art or da.heft and da.heft.art,
            "bis_erkannt": rund(da.erkannt),
            "lag": round(da.bis - da.ab, 2),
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
