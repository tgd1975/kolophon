"""ISBN-Strichcodes in einem Graubild: zwei Leser, zuletzt der Ausschnitt vergrößert und nachgeschärft.

Es werden alle gültigen ISBNs gemeldet, nicht die erste: Bei zwei verschiedenen entscheidet niemand.
Dabei fällt die ISSN ab, falls einer der Codes von einer Zeitschrift ist.
"""
import math
from typing import NamedTuple

import cv2
import numpy as np
import zxingcpp
from kolophon_core.hefte import issn_aus_strichcode
from kolophon_core.isbn import isbn13


class Fund(NamedTuple):
    isbns: frozenset[str]
    kasten: np.ndarray | None  # Ecken des größten gefundenen Strichcodes, auch eines unlesbaren
    issns: frozenset[str] = frozenset()


def _gueltig(text: str) -> bool:
    """Genau eine ISBN-13; andere Strichcodes und Preiscodes zählen nicht."""
    return len(text) == 13 and isbn13(text) == text


def breite(kasten: np.ndarray | None) -> float:
    if kasten is None:
        return 0
    return max(math.dist(kasten[0], kasten[1]), math.dist(kasten[1], kasten[2]))


def _ausschnitt(grau: np.ndarray, kasten: np.ndarray | None) -> np.ndarray:
    h, b = grau.shape
    l, o, r, u = b // 4, h // 5, b - b // 4, h - h // 5
    if kasten is not None:
        rand = int(breite(kasten) * 0.3) + 10
        (kl, ko), (kr, ku) = kasten.min(0), kasten.max(0)
        l, o = max(0, int(kl) - rand), max(0, int(ko) - rand)
        r, u = min(b, int(kr) + rand), min(h, int(ku) + rand)
    return grau[o:u, l:r]


class Strichcodeleser:
    def __init__(self):
        self._opencv = cv2.barcode.BarcodeDetector()

    def lies(self, grau: np.ndarray, gruendlich: bool = True) -> Fund:
        codes, kasten = self._beide(grau)
        isbns = set(filter(_gueltig, codes))
        if not isbns and (gruendlich or kasten is not None):
            teil = _ausschnitt(grau, kasten)
            if teil.size:
                teil = cv2.resize(teil, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
                for staerke in (0, 2.5):
                    if staerke:
                        weich = cv2.GaussianBlur(teil, (0, 0), 4)
                        teil = cv2.addWeighted(teil, 1 + staerke, weich, -staerke, 0)
                    mehr = self._beide(teil)[0]
                    codes |= mehr
                    if isbns := set(filter(_gueltig, mehr)):
                        break
        return Fund(frozenset(isbns), kasten, frozenset(filter(None, map(issn_aus_strichcode, codes))))

    def _beide(self, grau: np.ndarray) -> tuple[set[str], np.ndarray | None]:
        """Alle gelesenen Codes, noch ungeprüft, und der Kasten um den größten."""
        _, texte, punkte, _ = self._opencv.detectAndDecodeMulti(grau)
        codes = set(filter(None, texte or ()))
        codes |= {c.text for c in zxingcpp.read_barcodes(grau, formats=zxingcpp.BarcodeFormat.EAN13)}
        ecken = list(punkte) if punkte is not None else []
        return codes, max(ecken, key=cv2.contourArea, default=None)
