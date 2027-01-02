"""Mehrere ISBN an einem Buch: wann gefragt wird, und welche Nummer dann noch von selbst zählt.

Im Zweifel eine Frage zu viel: Hat das liegende Buch auch nur einmal mehrere gezeigt, zählt aus dem
Aufdruck keine mehr ohne Wahl. Ein anderes Buch meldet `buchwechsel` am Bild. Sieht es gleich aus, verrät
es erst seine Nummer: Nach einer Bewegung steht keine der gesehenen mehr da.
"""
_NIE = float("-inf")


class Auswahlzaehler:
    def __init__(self, gleiche: int, weg: float):
        self._gleiche, self._weg = gleiche, weg
        self.anderes_buch()

    def anderes_buch(self) -> None:
        """Ab jetzt gilt alles neu."""
        self.buch = object()  # sagt, zu welchem liegenden Buch eine Frage gehört
        self._gesehen: frozenset[str] = frozenset()  # alle Nummern, seit mehrere zugleich da waren
        self._gefragt: frozenset[str] = frozenset()
        self._gefragt_um = _NIE
        self.gewaehlt = False
        self._male = 0  # Lesungen des Aufdrucks mit Nummer, seit mehrere da waren
        self._codes: frozenset[str] = frozenset()  # zuletzt mehrere Strichcodes zugleich
        self._codes_male = 0
        self._codes_um: dict[str, float] = {}  # je Nummer: wann zuletzt neben einer anderen
        self._um = _NIE  # wann zuletzt eine der gesehenen Nummern da war
        self._fremd: dict[str, tuple] = {}  # Lesungen ohne jede: je Art die Nummern und wie oft in Folge

    def _vielleicht_anderes(self, art: str, nummern: frozenset[str], um: float, bewegt: float) -> bool:
        """Nach einer Bewegung steht keine der gesehenen Nummern mehr da. Kommt dasselbe so oft in Folge,
        wie fürs Zählen nötig, liegt ein anderes Buch. True: noch nicht sicher, die Lesung gilt noch nicht."""
        if not self._gesehen or nummern & self._gesehen:
            self._um = um
            self._fremd.clear()
            return False
        if bewegt <= self._um:  # unbewegt: am selben Buch kam eine dazu
            return False
        vorige, male = self._fremd.get(art, (None, 0))
        male = male + 1 if nummern == vorige else 1
        self._fremd[art] = (nummern, male)
        if male < self._gleiche:
            return True
        self.anderes_buch()
        self._um = um
        return False

    def gedruckt(self, nummern: frozenset[str], um: float = _NIE, bewegt: float = _NIE) -> None:
        """Die Nummern einer Lesung des Aufdrucks vom Bild von `um`."""
        if not nummern:
            return
        vorher = self.buch
        if self._vielleicht_anderes("druck", nummern, um, bewegt):
            return
        if len(nummern) > 1 or self._gesehen:
            if self.buch is not vorher:  # die Lesungen davor waren schon dieses Buch
                self._male = self._gleiche - 1
            self._gesehen |= nummern
            self._male += 1

    def codes(self, isbns: frozenset[str], jetzt: float, bewegt: float = _NIE) -> frozenset[str]:
        """Die ISBN-Strichcodes eines Bildes. Zurück: die Menge, wenn mehrere oft genug gleich da waren."""
        vorher = self.buch
        unklar = bool(isbns) and self._vielleicht_anderes("code", isbns, jetzt, bewegt)
        if len(isbns) > 1:
            self._codes_um.update(dict.fromkeys(isbns, jetzt))
        if len(isbns) < 2 or unklar:
            self._codes_male = 0
            return frozenset()
        if self.buch is not vorher:
            self._codes, self._codes_male = isbns, self._gleiche - 1
        self._codes_male = self._codes_male + 1 if self._codes_male and isbns == self._codes else 1
        self._codes = isbns
        self._gesehen |= isbns
        return isbns if self._codes_male >= self._gleiche else frozenset()

    def faellig(self, jetzt: float, bewegt: float) -> tuple[frozenset[str], frozenset[str]]:
        """Wonach jetzt zu fragen ist, sonst leer. Dazu die Frage, die diese ersetzt: nur die zum selben,
        seither unbewegten Buch."""
        if max(self._male, self._codes_male) < self._gleiche or self._gesehen <= self._gefragt:
            return frozenset(), frozenset()
        ersetzt = self._gefragt if bewegt <= self._gefragt_um else frozenset()
        self._gefragt, self._gefragt_um = self._gesehen, jetzt
        return self._gefragt, ersetzt

    def darf(self, isbn: str, strichcode: bool, jetzt: float) -> bool:
        """Darf diese eine Nummer von selbst zählen?"""
        if self.gewaehlt and isbn in self._gefragt:
            return False
        if strichcode:  # von zwei Codes setzt einer kurz aus: noch kein einzelner
            return jetzt - self._codes_um.get(isbn, _NIE) > self._weg
        return not self._gesehen

    def beantwortet(self, buch: object) -> None:
        """Ein Mensch hat auf der Seite gewählt. `buch`: zu welchem liegenden Buch die Frage gehörte."""
        if buch is self.buch:
            self.gewaehlt = True

    def hinweis(self, sicht: frozenset[str], isbn: str | None) -> str | None:
        """Was dazu auf der Seite steht. `sicht`: die mehreren Nummern, die gerade zu sehen sind."""
        if not sicht:
            if isbn not in self._gesehen:
                return None
            sicht = self._gesehen
        wort = "Zwei" if len(sicht) == 2 else "Mehrere"
        if not sicht <= self._gefragt:
            return f"{wort} verschiedene ISBN, weiter still halten"
        if self.gewaehlt:
            return "Gelesen – nächstes Buch"
        return f"{wort} ISBN: eine wählen oder nächstes Buch"
