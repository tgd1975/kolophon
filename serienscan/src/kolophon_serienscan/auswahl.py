"""Mehrere ISBN an einem Buch: wann gefragt wird, und wann eine allein die Frage beantwortet.

Gefragt wird einmal je liegendem Buch. Es gilt als weg, wenn ein anderes gemeldet wird oder wenn nach
einer Bewegung im Aufdruck mehrmals keine ISBN mehr steht.
"""
import numpy as np

_NIE = float("-inf")


class Auswahlzaehler:
    def __init__(self, gleiche: int, leere: int, weg: float, ruhig: float):
        self._gleiche, self._leere, self._weg, self._ruhig = gleiche, leere, weg, ruhig
        # Strichcodes
        self._codes: frozenset[str] = frozenset()  # zuletzt mehrere zugleich
        self._codes_male, self._codes_um = 0, _NIE
        self.vergiss()

    def vergiss(self) -> None:
        """Das Buch ist weg."""
        self._nummern: frozenset[str] = frozenset()  # die des Buchs, das zuletzt gezählt oder gefragt wurde
        self.gefragt = self.gewaehlt = False
        self._um, self._bild, self._leer = _NIE, None, 0

    def _merke(self, nummern: frozenset[str], jetzt: float) -> None:
        self.vergiss()
        self._nummern, self._um = nummern, jetzt

    def codes(self, isbns: frozenset[str], jetzt: float) -> frozenset[str]:
        """Die ISBN-Strichcodes eines Bildes. Zurück: die Menge, wenn mehrere oft genug gleich da waren."""
        if len(isbns) < 2:
            self._codes_male = 0
            return frozenset()
        self._codes_male = self._codes_male + 1 if self._codes_male and isbns == self._codes else 1
        self._codes, self._codes_um = isbns, jetzt
        return isbns if self._codes_male >= self._gleiche else frozenset()

    def frage(self, menge: frozenset[str], jetzt: float, bild: np.ndarray) -> frozenset[str]:
        """Zurück: die Menge, wenn jetzt nach ihr zu fragen ist. `bild`: verkleinert, wie bei der Frage."""
        schon = menge <= self._nummern if self.gefragt else menge & self._nummern
        if not menge or schon:
            return frozenset()
        self._merke(menge, jetzt)
        self.gefragt, self._bild = True, bild
        return menge

    def darf(self, isbn: str, strichcode: bool, bewegt: float, bild: np.ndarray, jetzt: float) -> bool:
        """Darf diese eine Nummer zählen?"""
        if isbn not in self._nummern:
            return True
        if self.gewaehlt:
            return False
        if not self.gefragt:
            return True
        if strichcode:  # zwei Codes, von denen einer kurz aussetzt, sind noch keine Antwort
            return isbn not in self._codes or jetzt - self._codes_um > self._weg
        # Am unveränderten Bild hat nur die Texterkennung eine übersehen: Das wäre geraten
        return bewegt > self._um or float(abs(bild - self._bild).mean()) > self._ruhig

    def gezaehlt(self, isbn: str, jetzt: float) -> frozenset[str]:
        """Eine Nummer wurde gezählt. Zurück: die Frage, die damit beantwortet ist."""
        if self.gefragt and isbn in self._nummern:
            self.gewaehlt = True  # die übrigen Nummern dieses Buchs zählen jetzt nicht mehr
            return self._nummern
        self._merke(frozenset({isbn}), jetzt)
        return frozenset()

    def beantwortet(self, nummern: frozenset[str]) -> None:
        """Ein Mensch hat auf der Seite gewählt."""
        if nummern <= self._nummern:
            self.gewaehlt = True

    def lesung(self, isbn_im_bild: bool, bewegt: float) -> None:
        """Eine neue Lesung des Aufdrucks."""
        if isbn_im_bild:
            self._leer = 0
        elif bewegt > self._um:
            self._leer += 1
            if self._leer >= self._leere:
                self.vergiss()

    def hinweis(self, sicht: frozenset[str], isbn: str | None) -> str | None:
        """Was dazu auf der Seite steht. `sicht`: die mehreren Nummern, die gerade zu sehen sind."""
        if not sicht:
            if not (self.gefragt and isbn in self._nummern):
                return None
            sicht = self._nummern
        wort = "Zwei" if len(sicht) == 2 else "Mehrere"
        if not sicht & self._nummern:
            return f"{wort} verschiedene ISBN, weiter still halten"
        if self.gewaehlt or not self.gefragt:
            return "Gelesen – nächstes Buch"
        return f"{wort} ISBN: eine wählen oder nächstes Buch"
