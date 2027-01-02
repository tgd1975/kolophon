"""Die gedruckte ISBN: Texterkennung am eigenen Rechner, nebenher, solange kein Strichcode da ist.

Es gilt nur, was zweimal gleich gelesen wurde und eine richtige Prüfziffer hat. Stehen zwei
verschiedene im Bild, bleibt es offen. Steht neben einer eine halb gelesene, wird erst noch einige
Male gelesen. Bestätigt wird am ganzen Bild: Auf derselben Seite stehen oft die ISBN der
Originalausgabe und die des Taschenbuchs.
"""
import re
import threading
from collections.abc import Callable, Sequence
from typing import NamedTuple

import numpy as np
from kolophon_core.hefte import Kennzeichen, kennzeichen_im_text
from kolophon_core.isbn import isbn13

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
# In einer 13-stelligen stecken zufällig manchmal zehn Ziffern mit gültiger Prüfziffer
_PRAEFIX = re.compile(rf"9{_TRENNER}7{_TRENNER}[89]")
_ES_GEHT_WEITER = re.compile(rf"{_TRENNER}\d")


def _alte_ziffern(zeilen: Sequence[str]) -> list[str]:
    return [_ALTE.sub(lambda t: t[0].translate(_ZIFFERN), zeile) for zeile in zeilen]


def _bereinigt(zeilen: Sequence[str]) -> list[str]:
    return [_ETIKETT.sub(r"\1", zeile) for zeile in _alte_ziffern(zeilen)]


def _zehnstellige(muster: re.Pattern, text: str) -> list[str]:
    """Ohne den Anfang einer 13-stelligen, auch wenn die selbst falsch gelesen ist."""
    return [t[1] for t in muster.finditer(text)
            if not (_PRAEFIX.match(t[1]) and _ES_GEHT_WEITER.match(text, t.end()))]


def isbns_im_text(zeilen: Sequence[str]) -> set[str]:
    """Alle gedruckten ISBNs als ISBN-13. Zehnstellige zählen nur mit „ISBN“ davor oder allein in
    einer Zeile, sonst ginge auch eine Telefonnummer durch."""
    zeilen = _bereinigt(zeilen)
    text = "  ".join(zeilen)
    roh = [t[0] for t in _DREIZEHN.finditer(text)] + _zehnstellige(_ZEHN, text)
    roh += [z for zeile in zeilen for z in _zehnstellige(_ZEHN_GESTOERT, zeile)]
    roh += [z for zeile in zeilen if _ALLEIN.fullmatch(z := zeile.strip())]
    return set(filter(None, (isbn13(re.sub(r"[^\dXx]", "", z)) for z in roh)))


def halbe_isbn(zeilen: Sequence[str]) -> bool:
    """Eine Zeile nennt „ISBN“ und viele Ziffern, ergibt aber keine Nummer: Da steht eine, die sich
    nicht lesen ließ."""
    zeilen = _bereinigt(zeilen)
    for n, zeile in enumerate(zeilen):
        if not (wort := re.search(_WORT, zeile)) or isbns_im_text([zeile]):
            continue
        ziffern = sum(len(_AEHNLICH.findall(teil))
                      for teil in zeile[wort.end():].split() if re.search(r"\d", teil))
        # Geht die Nummer in der nächsten Zeile weiter, ist sie nicht halb
        weiter = isbns_im_text(zeilen[n:n + 2]) - isbns_im_text(zeilen[n + 1:n + 2])
        if ziffern >= _HALB and not weiter:
            return True
    return False


class Befund(NamedTuple):
    """Was die letzte Lesung für ein Heft ohne ISBN ergab; `hefte` zählt mit."""

    nummer: int = 0  # der Lesung, fortlaufend
    isbn: bool = False  # eine ISBN stand im Bild: Dann zählt nur sie
    kennzeichen: Kennzeichen | None = None


def rapidocr(konfig) -> Callable[[np.ndarray], list]:
    """`ocr(graubild)` liefert je Zeile `(Ecken, Text)`."""
    from rapidocr_onnxruntime import RapidOCR

    leser = RapidOCR(intra_op_num_threads=konfig["faeden_ocr"], inter_op_num_threads=1,
                     det_limit_type="max", det_limit_side_len=konfig["ocr_seite"])

    def lies(grau: np.ndarray) -> list:
        ergebnis = leser(np.dstack([grau] * 3))[0] or ()
        return [(ecken, text) for ecken, text, *_ in ergebnis]

    return lies


class Textleser:
    """`gib` reicht ein Bild an den eigenen Faden; `isbn` steht erst nach `gleiche` gleichen Lesungen
    und fällt nach `leere` Lesungen ohne eine.

    Zu jedem Bild darf derselbe Ausschnitt im Grünkanal kommen. Er ist dran, wenn die Lesung davor im
    anderen Kanal nichts brachte (`gruen`): Zarte rote Schrift hat im Rotkanal kaum Kontrast.

    Eine halb gelesene ISBN daneben schiebt nur auf, höchstens `versuche` Lesungen am selben Bild: Manche
    ist falsch gedruckt und wird nie gültig.

    `ocr` darf auch eine Funktion sein, die den Leser erst beim ersten Bild baut.
    """

    def __init__(self, ocr: Callable[[np.ndarray], list], gleiche: int, leere: int, versuche: int):
        self._ocr, self._gleiche, self._leere, self._male = ocr, gleiche, leere, 0
        self._versuche, self._halbe = versuche, 0  # Lesungen dieses Bilds mit einer halben
        self._auftrag: tuple | None = None
        self.gruen = False  # die nächste Lesung nimmt den Grünkanal
        self.isbn: str | None = None
        self.befund = Befund()
        self.zwei = False  # zwei verschiedene im letzten Bild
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

    def gib(self, bild: np.ndarray, gruen: np.ndarray | None = None) -> None:
        self._auftrag = (bild, gruen)
        self._neu.set()

    def neues_bild(self) -> None:
        """Es hat sich etwas bewegt: wieder zuerst Rot, und alle Versuche stehen offen."""
        self.leerlauf, self.gruen, self._halbe = 0, False, 0

    def vergiss(self) -> None:
        self.isbn = self._vorher = self._ort = None
        self.zwei, self._male = False, 0

    def abarbeiten(self) -> None:
        if (auftrag := self._auftrag) is not None:
            self._auftrag = None
            self.lese(*auftrag)

    def _lauf(self) -> None:
        while not self._aus:
            self._neu.wait(0.5)
            self._neu.clear()
            if not self._aus:
                self.abarbeiten()

    def lese(self, bild: np.ndarray, gruen: np.ndarray | None = None) -> None:
        war_gruen = self.gruen and gruen is not None
        if war_gruen:
            bild = gruen
        h, b = bild.shape
        # Nach der Bestätigung genügt die Zeile von vorhin
        l, o, r, u = self._ort or (0, 0, b, h)
        zeilen = self._ocr(bild[o:u, l:r])
        texte = [text for _, text in zeilen]
        isbns, halb = isbns_im_text(texte), halbe_isbn(texte)
        self._halbe += halb
        halb = halb and self._halbe <= self._versuche
        da = bool(isbns) or halb  # Auch eine unlesbare ISBN heißt: kein Heft ohne ISBN
        kennzeichen = None if da else kennzeichen_im_text(_alte_ziffern(texte))
        self.befund = Befund(self.befund.nummer + 1, da, kennzeichen)
        zwei = len(isbns) > 1
        if zwei:
            self.vergiss()
        elif halb and (self.isbn is None or isbns - {self.isbn}):
            self.vergiss()  # Da steht noch eine: Nichts gilt, bis alles lesbar ist
            isbns = set()
        if gruen is not None:
            self.gruen = war_gruen != (not isbns and not kennzeichen)
        self.zwei = zwei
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
        self._ort = self._zeile(zeilen, {isbn}, (l, o), (b, h)) if self.isbn == isbn else None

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
