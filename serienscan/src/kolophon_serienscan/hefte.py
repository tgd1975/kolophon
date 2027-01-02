"""Hefte ohne ISBN: wann eines gemeldet wird, und wann eine ISBN es wieder zurücknimmt.

Gemeldet wird erst, wenn die Nummer mehrmals gleich da war und sich keine ISBN gezeigt hat. Ob ein
Heft noch liegt, sagt die Bewegung im Bild: Die Texterkennung liest ein liegendes Buch nur selten,
ihre Lesungen taugen dafür nicht.
"""
from kolophon_core.hefte import Kennzeichen

from .aufdruck import Befund

_NIE = float("-inf")


class Heftzaehler:
    def __init__(self, gleiche: int, sekunden: float, leere: int, weg: float):
        """`gleiche` Lesungen ohne ISBN; ein Strichcode auch nach `sekunden` ohne jede Lesung."""
        self._gleiche, self._sekunden, self._leere, self._weg = gleiche, sekunden, leere, weg
        # Gedruckt
        self._vorher: Kennzeichen | None = None
        self._gedruckt: Kennzeichen | None = None
        self._male = self._leer = 0
        # Strichcode
        self._code: str | None = None
        self._code_seit = self._code_da = _NIE
        self._code_lesungen = 0  # Lesungen des Aufdrucks ohne ISBN, seit er da ist
        # Gemeldetes
        self._gemeldet: Kennzeichen | None = None
        self._gemeldet_um = self._isbn_um = _NIE

    def _vergiss_gedruckt(self) -> None:
        self._vorher = self._gedruckt = None
        self._male = self._leer = 0

    def lesung(self, befund: Befund, jetzt: float) -> bool:
        """Eine Lesung des Aufdrucks. True: Eine Nummer wiederholt sich, gleich noch einmal lesen."""
        if befund.isbn:
            self._vergiss_gedruckt()
            self._code_seit, self._code_lesungen = jetzt, 0
            return False
        self._code_lesungen += 1
        k = befund.kennzeichen
        if k is None:
            self._leer += 1
            if self._leer >= self._leere:
                self._vergiss_gedruckt()
            return False
        self._male = self._male + 1 if k == self._vorher else 1
        self._vorher, self._leer = k, 0
        if self._male >= self._gleiche:
            self._gedruckt = k
        elif self._gedruckt != k:
            self._gedruckt = None
        return 1 < self._male <= self._gleiche

    def strichcode(self, issns: frozenset[str], jetzt: float) -> None:
        """Die ISSNs aus den Strichcodes eines Bildes ohne ISBN-Code."""
        if len(issns) == 1:
            issn = next(iter(issns))
            if issn != self._code:
                self._code, self._code_seit, self._code_lesungen = issn, jetzt, 0
            self._code_da = jetzt
        elif issns or jetzt - self._code_da > self._weg:
            self._code = None

    def isbn(self, jetzt: float) -> None:
        """Eine ISBN ist im Bild: Dann zählt nur sie."""
        self._isbn_um, self._code = jetzt, None
        self._vergiss_gedruckt()

    @property
    def sieht_strichcode(self) -> bool:
        return self._code is not None

    def kandidat(self, jetzt: float) -> Kennzeichen | None:
        """Die Reclam-Nummer geht vor, sie nennt das Werk; sonst zählt der Strichcode."""
        if self._gedruckt and self._gedruckt.art == "reclam":
            return self._gedruckt
        if self._code and (self._code_lesungen >= self._gleiche
                           or jetzt - self._code_seit >= self._sekunden):
            return Kennzeichen("issn", self._code)
        return self._gedruckt

    def _sichtbar(self, k: Kennzeichen) -> bool:
        return k == self._gedruckt or (k.art == "issn" and k.nummer == self._code)

    def nimm(self, jetzt: float, bewegt: float, gezaehlt: bool) -> Kennzeichen | None:
        """Das Heft, wenn jetzt eines zu melden ist. `bewegt`: wann sich zuletzt etwas bewegt hat.
        `gezaehlt`: Vor der Kamera ist noch ein Buch, das über seine ISBN gezählt wurde."""
        if self._gemeldet and bewegt > self._gemeldet_um and not self._sichtbar(self._gemeldet):
            self._gemeldet = None
        k = self.kandidat(jetzt)
        if k is None or gezaehlt or self._gemeldet or bewegt <= self._isbn_um:
            return None
        self._gemeldet, self._gemeldet_um = k, jetzt
        return k

    def zurueck(self, bewegt: float) -> Kennzeichen | None:
        """Beim Zählen einer ISBN: das gemeldete Heft, falls es seither unbewegt liegt."""
        if not self._gemeldet or bewegt > self._gemeldet_um:
            return None
        k, self._gemeldet = self._gemeldet, None
        return k

    def liegt(self, bewegt: float) -> bool:
        """Das Heft vor der Kamera ist schon gemeldet."""
        return bool(self._gemeldet) and (
            bewegt <= self._gemeldet_um or self._sichtbar(self._gemeldet))
