"""Ein physisches Buch, wie es sich aus den Rohdaten ergibt."""
from dataclasses import dataclass, field
from datetime import datetime

from kolophon_core.bewertung import Bewertung
from kolophon_core.buch import Buch
from kolophon_core.korrekturen import Angabe, Ereignis
from kolophon_core.sperre import Sperrangaben, geltende_entscheidung, gesperrt, status_mit_sperre
from kolophon_core.status import Verlauf
from kolophon_core.vertragsfelder import gescannte_isbn

from . import ausgaben

ORTSFELDER = ("raum", "kasten", "boden", "reihe", "position")


@dataclass
class Exemplar:
    kennung: str
    funde: list[str] = field(default_factory=list)
    aufnahme: str | None = None
    aufnahmen: list[str] = field(default_factory=list)
    orte: list[tuple[datetime, str, dict]] = field(default_factory=list)  # Zeit, Ursache, Standort
    gelesen: dict = field(default_factory=dict)  # vom Rücken
    seiten: dict = field(default_factory=dict)  # von den Seiten eines Buchs
    impressum_isbn: str | None = None  # sucht im Katalog, ist aber kein Scan
    ruecken: object = None  # `core.funde.Ruecken`
    ruecken_sha256: str | None = None
    breite_relativ: float | None = None
    hoehe_relativ: float | None = None
    barcodes: list[Ereignis] = field(default_factory=list)
    zeit: datetime | None = None
    wahl: ausgaben.Wahl = field(default_factory=ausgaben.Wahl)
    wahl_offen: bool = False  # das Modell hat noch nicht gewählt
    # Zu oft gescheitert: Darauf wartet niemand mehr
    abfrage_aufgegeben: bool = False
    wahl_aufgegeben: bool = False
    # Vormerkungen, die mit einer Sichtung kamen, und offene Fragen (`core.sperre`)
    offene: frozenset[str] = frozenset()
    zurueckgestellt: bool = False
    # Für den digitalen Zwilling (`schritte/spuren.py`): Aufgabe und Eingabe -> Text der Frage
    fragen: dict[tuple[str, str], str] = field(default_factory=dict)
    nachgeschlagen: set[tuple] = field(default_factory=set)  # Katalog und Suche, auch ohne Antwort
    # nach den Ereignissen
    ereignisse: list[Ereignis] = field(default_factory=list)
    stand: dict[str, Angabe] = field(default_factory=dict)
    ausgabe: str | None = None
    erkennung: str = "unlesbar"
    bestaetigt: bool = False
    verlauf: Verlauf | None = None
    angaben: Sperrangaben | None = None
    buch: Buch | None = None
    bewertung: Bewertung | None = None  # nur beim Auflösen, `bewerten`

    def wert(self, feld: str):
        angabe = self.stand.get(feld)
        return angabe.wert if angabe else None

    def menschlich(self, feld: str):
        angabe = self.stand.get(feld)
        return angabe.wert if angabe and angabe.bestaetigt else None

    @property
    def isbn_gescannt(self) -> str | None:
        return gescannte_isbn(self.ereignisse)

    @property
    def standort(self) -> dict:
        return standorte(self)[-1]

    @property
    def paket(self) -> str | None:
        """Ein Paket wirkt erst bei freiem Buch; die Bibliothek verkauft nichts."""
        frei = self.bewertung is not None and self.bewertung.freigabe.darf
        return self.menschlich("paket") if frei else None

    @property
    def status(self) -> str:
        return str(status_mit_sperre(self.angaben))

    @property
    def vorgemerkt(self) -> bool:
        return gesperrt(self.angaben)

    @property
    def entscheidung(self) -> str | None:
        """Erst, wenn kein Grund mehr offen ist."""
        art = geltende_entscheidung(self.angaben)
        return None if art is None else str(art)


def ort(raum, kasten, boden, reihe=None, position=None) -> dict:
    return {"raum": raum, "kasten": kasten, "boden": boden, "reihe": reihe, "position": position}


def standorte(e: Exemplar) -> list[dict]:
    """Der Verlauf aus Aufnahmen, Scans und Änderungen von Hand; Gleiches nacheinander zählt einmal."""
    eintraege = list(e.orte) + [
        (x.zeitpunkt, x.kennung, dict(x.wert)) for x in e.ereignisse if x.feld == "standort"
    ]
    verlauf: list[tuple] = []
    for zeit, _, wo in sorted(eintraege, key=lambda o: (o[0], o[1])):
        werte = {n: wo.get(n) for n in ORTSFELDER}
        if verlauf and verlauf[-1][0] == zeit:
            verlauf.pop()
        if not verlauf or verlauf[-1][1] != werte:
            verlauf.append((zeit, werte))
    bis = [zeit for zeit, _ in verlauf[1:]] + [None]
    return [
        {"exemplar": e.kennung, **werte, "gueltig_von": zeit, "gueltig_bis": ende}
        for (zeit, werte), ende in zip(verlauf, bis)
    ]
