"""Die gedruckte ISBN: Texterkennung am eigenen Rechner, nebenher, solange kein Strichcode da ist.

Es gilt nur, was zweimal gleich gelesen wurde und eine richtige Prüfziffer hat. Stehen zwei
verschiedene im Bild, bleibt es offen.
"""
import re
import threading
import time
from collections import deque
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

# Sieht nach einer ISBN aus, auch wenn sie nicht stimmt
_NACH_ISBN = re.compile(rf"{_WORT}\W{{0,5}}\d|97[89][-‐-―\s]?\d{{1,5}}[-‐-―\s]?\d{{3}}|"
                        r"(?<!\d)\d{1,5}[-‐-―]\d{2,7}[-‐-―]\d{1,7}[-‐-―][\dXx]")


def _alte_ziffern(zeilen: Sequence[str]) -> list[str]:
    return [_ALTE.sub(lambda t: t[0].translate(_ZIFFERN), zeile) for zeile in zeilen]


def isbns_im_text(zeilen: Sequence[str]) -> set[str]:
    """Alle gedruckten ISBNs als ISBN-13. Zehnstellige zählen nur mit „ISBN“ davor oder allein in
    einer Zeile, sonst ginge auch eine Telefonnummer durch."""
    zeilen = _alte_ziffern(zeilen)
    text = "  ".join(zeilen)
    roh = [t[0] for t in _DREIZEHN.finditer(text)] + [t[1] for t in _ZEHN.finditer(text)]
    roh += [t[1] for zeile in zeilen for t in _ZEHN_GESTOERT.finditer(zeile)]
    roh += [z for zeile in zeilen if _ALLEIN.fullmatch(z := zeile.strip())]
    return set(filter(None, (isbn13(re.sub(r"[^\dXx]", "", z)) for z in roh)))


class Befund(NamedTuple):
    """Was die letzte Lesung für ein Heft ohne ISBN ergab; `hefte` zählt mit."""

    nummer: int = 0  # der Lesung, fortlaufend
    isbn: bool = False  # eine ISBN stand im Bild: Dann zählt nur sie
    kennzeichen: Kennzeichen | None = None


class Lesung(NamedTuple):
    """Eine Textlesung für die Messung (messung.py)."""

    gegeben: float  # wann das Bild kam
    beginn: float
    ende: float
    befund: str  # „gelesen“ oder ein Schlüssel aus gruende.GRUENDE
    isbn: str | None
    roh: str  # was nach einer Nummer aussah, siehe `nur_nummern`


def befund_im_text(texte: Sequence[str], isbns: set[str], kennzeichen: Kennzeichen | None) -> str:
    if isbns:
        return "gelesen" if len(isbns) == 1 else "zwei_isbn"
    if kennzeichen:
        return kennzeichen.art
    if not texte:
        return "kein_text"
    return "nummer_ungueltig" if any(map(_NACH_ISBN.search, _alte_ziffern(texte))) else "keine_nummer"


def nur_nummern(texte: Sequence[str]) -> str:
    """Zeilen mit vielen Ziffern, ohne die übrigen Wörter: In einem Buch kann auch ein Name stehen."""
    zeilen = [" ".join(w if re.search(rf"\d|{_WORT}|[Ss][Ss][Nn]", w) else "…" for w in t.split())
              for t in texte if sum(map(str.isdigit, t)) > 5]
    return " | ".join(zeilen)[:80]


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

    `ocr` darf auch eine Funktion sein, die den Leser erst beim ersten Bild baut.
    """

    def __init__(self, ocr: Callable[[np.ndarray], list], gleiche: int, leere: int,
                 uhr: Callable[[], float] = time.monotonic):
        self._ocr, self._gleiche, self._leere, self._male = ocr, gleiche, leere, 0
        self._uhr = uhr
        self._auftrag: tuple[np.ndarray, float] | None = None
        self.lesungen: deque[Lesung] = deque(maxlen=50)  # für die Messung, sie holt sie ab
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

    def gib(self, bild: np.ndarray) -> None:
        self._auftrag = bild, self._uhr()
        self._neu.set()

    def vergiss(self) -> None:
        self.isbn = self._vorher = None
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

    def lese(self, bild: np.ndarray, gegeben: float | None = None) -> None:
        beginn = self._uhr()
        h, b = bild.shape
        # Zur Bestätigung genügt die Zeile von vorhin
        l, o, r, u = self._ort or (0, 0, b, h)
        zeilen = self._ocr(bild[o:u, l:r])
        texte = [text for _, text in zeilen]
        isbns = isbns_im_text(texte)
        self.befund = Befund(self.befund.nummer + 1, bool(isbns),
                             None if isbns else kennzeichen_im_text(_alte_ziffern(texte)))
        try:
            self.lesungen.append(Lesung(
                beginn if gegeben is None else gegeben, beginn, self._uhr(),
                befund_im_text(texte, isbns, self.befund.kennzeichen),
                next(iter(isbns)) if len(isbns) == 1 else None, nur_nummern(texte)))
        except Exception as fehler:  # nur die Messung: Das Lesen geht weiter
            print(f"Zeitmessung: eine Lesung fehlt ({type(fehler).__name__}).", flush=True)
        self._ort = self._zeile(zeilen, isbns, (l, o), (b, h))
        if len(isbns) > 1:
            self.vergiss()
            self.zwei = True
            return
        self.zwei = False
        if not isbns:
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

    @staticmethod
    def _zeile(zeilen: list, isbns: set[str], versatz: tuple, maße: tuple):
        if len(isbns) != 1:
            return None
        treffer = [ecken for ecken, text in zeilen if isbns_im_text([text]) == isbns]
        if not treffer:
            return None
        ecken = np.array(treffer[0])
        (l, o), (r, u) = ecken.min(0) + versatz, ecken.max(0) + versatz
        rand = 2 * (u - o) + 20
        return tuple(int(x) for x in (
            max(0, l - rand), max(0, o - rand), min(maße[0], r + rand), min(maße[1], u + rand)))
