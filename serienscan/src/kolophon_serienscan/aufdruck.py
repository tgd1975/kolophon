"""Die gedruckte ISBN: Texterkennung am eigenen Rechner, nebenher, solange kein Strichcode da ist.

Es gilt nur, was zweimal gleich gelesen wurde und eine richtige Prüfziffer hat. Nennt sich eine von
mehreren ausdrücklich die einer anderen Ausgabe (beschriftung.py), fällt sie weg. Stehen danach noch
mehrere verschiedene im Bild, wird gefragt. Steht neben einer eine halb gelesene, wird erst noch einige
Male gelesen. Bestätigt wird am ganzen Bild: Auf derselben Seite stehen oft die ISBN der
Originalausgabe und die des Taschenbuchs.
"""
import re
import threading
import time
from collections import deque
from collections.abc import Callable, Sequence
from functools import partial
from typing import NamedTuple

import numpy as np
from kolophon_core.hefte import Kennzeichen, kennzeichen_im_text
from kolophon_core.isbn import isbn13

from . import rechenwege
from .beschriftung import isbns_dieser_ausgabe

_TRENNER = r"[-‐-―·.: ]{0,3}"
_DREIZEHN = re.compile(rf"(?<!\d)9{_TRENNER}7{_TRENNER}[89](?:{_TRENNER}\d){{10}}(?!\d)")
# Ziffern in alter Schrift sehen aus wie Buchstaben: 1 wie I, 5 wie S, 0 wie o
_ALTE = re.compile(r"(?<=[\d‐-―-])[Il|SsOo]+(?=[\d‐-―-])")
_ZIFFERN = str.maketrans("Il|SsOo", "1115500")
_WORT = "[Ss][Bb][Nn]"  # Kapitälchen kommen als „1sBN“ an
# Auf älteren Umschlägen steht die Nummer allein, ohne „ISBN“: vier Teile, drei Striche, sonst nichts
_ALLEIN = re.compile(r"\d{1,5}[-‐-―]\d{1,7}[-‐-―]\d{1,7}[-‐-―][\dXx]")
_ZEHNSTELLIG = rf"(\d(?:{_TRENNER}\d){{8}}{_TRENNER}[\dXx])(?!\d)"
_ZEHN = re.compile(rf"{_WORT}\W{{0,5}}{_ZEHNSTELLIG}")
# Unter Preisaufklebern scheint oft Altes durch, das zwischen „ISBN“ und die Nummer gerät. Nur in
# derselben Zeile: Darunter kann eine Telefonnummer stehen
_ZEHN_GESTOERT = re.compile(rf"{_WORT}\D{{0,8}}{_ZEHNSTELLIG}")
# „ISBN-10:“ und „ISBN-13:“: Die Zahl gehört zum Wort, nicht zur Nummer
_ETIKETT = re.compile(rf"({_WORT})(?: ?[-‐-―] ?1[0Oo3](?![\d‐-―-])| ?1[0Oo3] ?:)")
_AEHNLICH = re.compile(r"[\dIl|SsOoXx]")
_HALB = 8  # so viele Ziffern oder Ähnliches hinter „ISBN“ sollten eine Nummer sein
# In einer 13-stelligen stecken zufällig manchmal zehn Ziffern mit gültiger Prüfziffer, auch wenn die Zeile
# genau danach abbricht. Zehnstellige, die so beginnen, zählen daher nie. Das trifft auch echte ISBN-10 aus
# Nigeria (Gruppe 978) und Indonesien (Gruppe 979), in Kauf genommen
_PRAEFIXE = ("978", "979")

_BUCHSTABEN = re.compile(rf"([Ii1]?{_WORT}|[Ii1]?[Ss][Ss][Nn])|[^\W\d_]{{2,}}")
# Sieht nach einer ISBN aus, auch wenn sie nicht stimmt
_NACH_ISBN = re.compile(rf"{_WORT}\W{{0,5}}\d|97[89][-‐-―\s]?\d{{1,5}}[-‐-―\s]?\d{{3}}|"
                        r"(?<!\d)\d{1,5}[-‐-―]\d{2,7}[-‐-―]\d{1,7}[-‐-―][\dXx]")


def _alte_ziffern(zeilen: Sequence[str]) -> list[str]:
    return [_ALTE.sub(lambda t: t[0].translate(_ZIFFERN), zeile) for zeile in zeilen]


def _bereinigt(zeilen: Sequence[str]) -> list[str]:
    return [_ETIKETT.sub(r"\1", zeile) for zeile in _alte_ziffern(zeilen)]


def _nur_ziffern(nummer: str) -> str:
    return re.sub(r"[^\dXx]", "", nummer)


def _angefangene(ziffern: str) -> bool:
    """Zehn Stellen, die der Anfang einer 13-stelligen sind, auch einer selbst falsch gelesenen."""
    return len(ziffern) == 10 and ziffern.startswith(_PRAEFIXE)


def isbns_im_text(zeilen: Sequence[str]) -> set[str]:
    """Alle gedruckten ISBNs als ISBN-13. Zehnstellige zählen nur mit „ISBN“ davor oder allein in
    einer Zeile, sonst ginge auch eine Telefonnummer durch."""
    zeilen = _bereinigt(zeilen)
    text = "  ".join(zeilen)
    roh = [t[0] for t in _DREIZEHN.finditer(text)] + [t[1] for t in _ZEHN.finditer(text)]
    roh += [t[1] for zeile in zeilen for t in _ZEHN_GESTOERT.finditer(zeile)]
    roh += [z for zeile in zeilen if _ALLEIN.fullmatch(z := zeile.strip())]
    return set(filter(None, (isbn13(z) for z in map(_nur_ziffern, roh) if not _angefangene(z))))


def halbe_isbn(zeilen: Sequence[str]) -> bool:
    """Eine Zeile nennt „ISBN“ und viele Ziffern, ergibt aber keine Nummer: Da steht eine, die sich
    nicht lesen ließ. Ebenso eine allein stehende, nach zehn Stellen abgeschnittene 13-stellige."""
    zeilen = _bereinigt(zeilen)
    for n, zeile in enumerate(zeilen):
        if wort := re.search(_WORT, zeile):
            rest = zeile[wort.end():]
        elif _ALLEIN.fullmatch(zeile.strip()) and _angefangene(_nur_ziffern(zeile)):
            rest = zeile
        else:
            continue
        if isbns_im_text([zeile]):
            continue
        ziffern = sum(len(_AEHNLICH.findall(teil)) for teil in rest.split() if re.search(r"\d", teil))
        # Geht die Nummer in der nächsten Zeile weiter, ist sie nicht halb
        weiter = isbns_im_text(zeilen[n:n + 2]) - isbns_im_text(zeilen[n + 1:n + 2])
        if ziffern >= _HALB and not weiter:
            return True
    return False


class Befund(NamedTuple):
    """Was die letzte Lesung ergab; `hefte` und `auswahl` zählen mit."""

    nummer: int = 0  # der Lesung, fortlaufend
    isbn: bool = False  # eine ISBN stand im Bild: Dann zählt nur sie
    kennzeichen: Kennzeichen | None = None
    nummern: frozenset[str] = frozenset()  # die ISBN der Lesung, ohne die anderer Ausgaben
    merkmal: tuple | None = None  # was `gib` zum Bild mitgegeben hat


class Lesung(NamedTuple):
    """Eine Textlesung für die Messung (messung.py)."""

    gegeben: float  # wann das Bild kam
    beginn: float
    ende: float
    befund: str  # „gelesen“ oder ein Schlüssel aus gruende.GRUENDE
    isbn: str | None
    roh: str  # was nach einer Nummer aussah, siehe `nur_nummern`
    heft: Kennzeichen | None = None


def befund_im_text(texte: Sequence[str], isbns: set[str], kennzeichen: Kennzeichen | None) -> str:
    if isbns:
        return "gelesen" if len(isbns) == 1 else "zwei_isbn"
    if kennzeichen:
        return kennzeichen.art
    if not texte:
        return "kein_text"
    return "nummer_ungueltig" if any(map(_NACH_ISBN.search, _alte_ziffern(texte))) else "keine_nummer"


def nur_nummern(texte: Sequence[str]) -> str:
    """Zeilen mit vielen Ziffern, ohne die übrigen Wörter: In einem Buch kann auch ein Name stehen, und
    die Texterkennung klebt ihn manchmal an eine Zahl."""
    def ohne_wort(t: re.Match) -> str:
        return t[0] if t[1] or not _AEHNLICH.sub("", t[0]) else "…"

    zeilen = [" ".join(_BUCHSTABEN.sub(ohne_wort, w) if re.search(rf"\d|{_WORT}|[Ss][Ss][Nn]", w) else "…"
                       for w in t.split())
              for t in texte if sum(map(str.isdigit, t)) > 5]
    return " | ".join(zeilen)[:80]


def rapidocr(konfig) -> Callable[[np.ndarray], list]:
    """`ocr(graubild)` liefert je Zeile `(Ecken, Text)`. Gerechnet wird auf dem ersten Weg aus `ocr_wege`,
    der geht (rechenwege.py); ohne Angabe mit onnxruntime."""

    def baue(weg: str):
        from rapidocr_onnxruntime import RapidOCR
        from rapidocr_onnxruntime.ch_ppocr_det.utils import DetPreProcess

        leser = RapidOCR(intra_op_num_threads=konfig["faeden_ocr"], inter_op_num_threads=1)
        # Die Zeilen im kleineren Bild suchen, gelesen wird im großen. Die Einstellung `det_limit_side_len`
        # übergeht die Bibliothek bei „max“ und nimmt für unsere Bilder immer 2000
        suche = leser.text_det
        suche.get_preprocess = lambda _: DetPreProcess(konfig["ocr_seite"], "max", suche.mean, suche.std)
        if weg == "openvino":
            from .ocr_openvino import ersetze

            ersetze(leser, konfig["faeden_ocr"])
        return leser

    wege = rechenwege.pruefe(konfig.get("ocr_wege", ["onnxruntime"]))
    rechne = rechenwege.Rueckfall([(rechenwege.WEGE[weg], partial(baue, weg)) for weg in wege])

    def lies(grau: np.ndarray) -> list:
        ergebnis = rechne(np.dstack([grau] * 3))[0] or ()
        return [(ecken, text) for ecken, text, *_ in ergebnis]

    return lies


class Textleser:
    """`gib` reicht ein Bild an den eigenen Faden; `isbn` steht erst nach `gleiche` gleichen Lesungen
    und fällt nach `leere` Lesungen ohne eine. `menge` sind die mehreren Nummern der letzten Lesung,
    `mehrere` dieselben, sobald sie `gleiche` Male hintereinander da waren.

    Zu jedem Bild darf derselbe Ausschnitt im Grünkanal kommen. Er ist dran, wenn die Lesung davor im
    anderen Kanal nichts brachte (`gruen`): Zarte rote Schrift hat im Rotkanal kaum Kontrast.

    Eine halb gelesene ISBN daneben schiebt nur auf, höchstens `versuche` Lesungen am selben Bild: Manche
    ist falsch gedruckt und wird nie gültig.

    `ocr` darf auch eine Funktion sein, die den Leser erst beim ersten Bild baut.
    """

    def __init__(self, ocr: Callable[[np.ndarray], list], gleiche: int, leere: int, versuche: int,
                 uhr: Callable[[], float] = time.monotonic):
        self._ocr, self._gleiche, self._leere, self._male = ocr, gleiche, leere, 0
        self._versuche, self._halbe = versuche, 0  # Lesungen dieses Bilds mit einer halben
        self._uhr = uhr
        self._auftrag: tuple | None = None
        self.gruen = False  # die nächste Lesung nimmt den Grünkanal
        self.lesungen: deque[Lesung] = deque(maxlen=50)  # für die Messung, sie holt sie ab
        self.isbn: str | None = None
        self.befund = Befund()
        self.zwei = False  # zwei verschiedene im letzten Bild
        self.menge: frozenset[str] = frozenset()
        self.mehrere: frozenset[str] = frozenset()
        self._menge_male = 0
        self.leerlauf = 0  # vergebliche Versuche am selben ruhigen Bild
        self._ort = None  # wo zuletzt etwas stand
        self._vorher: str | None = None
        self._leer = 0
        self._neu = threading.Event()
        self._aus = False
        self._faden: threading.Thread | None = None

    def starte(self) -> None:
        self._faden = threading.Thread(target=self._lauf, daemon=True)
        self._faden.start()

    def ende(self) -> None:
        self._aus = True
        self._neu.set()
        if self._faden:
            self._faden.join(5)

    def gib(self, bild: np.ndarray, gruen: np.ndarray | None = None, merkmal: tuple | None = None) -> None:
        """`merkmal` kommt mit dem Befund dieses Bilds zurück."""
        self._auftrag = (bild, gruen, self._uhr(), merkmal)
        self._neu.set()

    def neues_bild(self) -> None:
        """Es hat sich etwas bewegt: wieder zuerst Rot, und alle Versuche stehen offen."""
        self.leerlauf, self.gruen, self._halbe = 0, False, 0

    def vergiss(self) -> None:
        self.isbn = self._vorher = self._ort = None
        self.zwei, self._male = False, 0
        self.menge = self.mehrere = frozenset()
        self._menge_male = 0

    def abarbeiten(self) -> None:
        if (auftrag := self._auftrag) is not None:
            self._auftrag = None
            try:
                self.lese(*auftrag)
            except Exception as fehler:  # der Faden darf nicht still enden: Das nächste Bild geht vielleicht wieder
                self.leerlauf += 1  # ein vergeblicher Versuch, sonst käme dasselbe Bild ohne Ende
                print(f"Texterkennung: Ein Bild ließ sich nicht lesen ({type(fehler).__name__}).", flush=True)

    def _lauf(self) -> None:
        while not self._aus:
            self._neu.wait(0.5)
            self._neu.clear()
            if not self._aus:
                self.abarbeiten()

    def lese(self, bild: np.ndarray, gruen: np.ndarray | None = None, gegeben: float | None = None,
             merkmal: tuple | None = None) -> None:
        beginn = self._uhr()
        war_gruen = self.gruen and gruen is not None
        if war_gruen:
            bild = gruen
        h, b = bild.shape
        # Nach der Bestätigung genügt die Zeile von vorhin
        l, o, r, u = self._ort or (0, 0, b, h)
        zeilen = self._ocr(bild[o:u, l:r])
        texte = [text for _, text in zeilen]
        isbns, halb = isbns_dieser_ausgabe(texte, isbns_im_text), halbe_isbn(texte)
        ausgeschlossen = len(isbns) < len(isbns_im_text(texte))
        self._halbe += halb
        halb = halb and self._halbe <= self._versuche
        da = bool(isbns) or halb  # Auch eine unlesbare ISBN heißt: kein Heft ohne ISBN
        kennzeichen = None if da else kennzeichen_im_text(_alte_ziffern(texte))
        self.befund = Befund(self.befund.nummer + 1, da, kennzeichen, frozenset(isbns), merkmal)
        self._halte_fest(beginn if gegeben is None else gegeben, beginn, texte, isbns, halb)
        zwei = len(isbns) > 1
        menge = frozenset(isbns if zwei else ())
        male = self._menge_male + 1 if menge and menge == self.menge else int(zwei)
        if zwei:
            self.vergiss()
        elif halb and (self.isbn is None or isbns - {self.isbn}):
            self.vergiss()  # Da steht noch eine: Nichts gilt, bis alles lesbar ist
            isbns = set()
        if gruen is not None:
            self.gruen = war_gruen != (not isbns and not kennzeichen)
        self.zwei, self.menge, self._menge_male = zwei, menge, male
        self.mehrere = menge if male >= self._gleiche else frozenset()
        if zwei:
            return
        if not isbns:
            self._ort = None
            self._leer += 1
            self.leerlauf += 1
            if self._leer >= self._leere:
                self.vergiss()
            return
        self._leer = self.leerlauf = 0
        isbn = isbns.pop()
        self._male = self._male + 1 if isbn == self._vorher else 1
        self._vorher = isbn
        if self._male >= self._gleiche:
            self.isbn = isbn
        elif self.isbn != isbn:
            self.isbn = None
        # Nach einem Ausschluss bleibt es beim ganzen Bild: Im Ausschnitt fehlte die Beschriftung
        genuegt = self.isbn == isbn and not ausgeschlossen
        self._ort = self._zeile(zeilen, {isbn}, (l, o), (b, h)) if genuegt else None

    def _halte_fest(self, gegeben: float, beginn: float, texte: list[str], isbns: set[str], halb: bool) -> None:
        try:
            befund = "nummer_ungueltig" if halb and len(isbns) < 2 else befund_im_text(
                texte, isbns, self.befund.kennzeichen)
            self.lesungen.append(Lesung(gegeben, beginn, self._uhr(), befund,
                                        next(iter(isbns)) if len(isbns) == 1 else None, nur_nummern(texte),
                                        self.befund.kennzeichen))
        except Exception as fehler:  # nur die Messung: Das Lesen geht weiter
            print(f"Zeitmessung: eine Lesung fehlt ({type(fehler).__name__}).", flush=True)

    @staticmethod
    def _zeile(zeilen: list, isbns: set[str], versatz: tuple, maße: tuple):
        treffer = [ecken for ecken, text in zeilen if isbns_im_text([text]) == isbns]
        if not treffer:
            return None
        ecken = np.array(treffer[0])
        (l, o), (r, u) = ecken.min(0) + versatz, ecken.max(0) + versatz
        rand = 2 * (u - o) + 20
        return tuple(int(x) for x in (
            max(0, l - rand), max(0, o - rand), min(maße[0], r + rand), min(maße[1], u + rand)))
