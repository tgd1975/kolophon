"""Künstliche Kästen, Aufnahmen und Bücher für die Tests zum Umstellen. Titel sind erfunden."""
from datetime import datetime, timedelta, timezone

from kolophon_core.buch import Buch
from kolophon_core.durchgang import Aufnahme, durchgaenge
from kolophon_core.plaetze import Platz, Wohnungen
from kolophon_core.sichtungen import FRAGE, Sichtung, Umfeld
from kolophon_core.umstellen import entscheiden

T = datetime(2030, 1, 1, tzinfo=timezone.utc)
PAUSE = timedelta(minutes=30)
AUTOR = "Aurelia Fantasius"


def zeit(stunden: float) -> datetime:
    return T + timedelta(hours=stunden)


def buch(titel: str | None, autor: str | None = AUTOR, **mehr) -> Buch:
    return Buch("", titel=titel, autoren=(autor,) if titel and autor else (), **mehr)


class Welt:
    """Ein Bestand, der sich über mehrere Läufe aufbaut.

    Jeder Rücken ist ein Titel (None: unlesbar) oder ein dict mit `titel` und weiteren Feldern der
    Sichtung; `ruecken` nennt das Bild, sonst hat jedes Vorkommen ein eigenes.
    """

    def __init__(self, wohnungen: Wohnungen | None = None):
        self.wohnungen = wohnungen or Wohnungen()
        self.aufnahmen: dict[str, Aufnahme] = {}
        self.buecher = {}
        self.zeilen = {}
        self.fragen = {}
        self.sichtungen: dict[str, Sichtung] = {}
        self.urteile: dict[tuple, str | None] = {}
        self.urteil = "passt"  # wenn `urteile` nichts nennt
        self.verglichen: list[tuple] = []
        self.ohne_beleg: set = set()
        self.wartet: set[str] = set()  # Kennungen wartender Sichtungen
        self.um = None

    # --- Was fotografiert und gescannt wird ---

    def foto(self, name: str, stunde: float, ruecken: list, *, kasten="K01", boden="B1",
             ganzer=False, minuten: float = 5) -> list[Sichtung]:
        bis = zeit(stunde)
        self.aufnahmen[name] = Aufnahme(
            name, kasten, None if ganzer else boden, bis - timedelta(minutes=minuten), bis, ganzer)
        ergebnis = []
        for platz, r in enumerate(ruecken, start=1):
            r = r if isinstance(r, dict) else {"titel": r}
            r = dict(r)
            titel = r.pop("titel")
            werk = r.pop("buch", None) or buch(titel)
            f = r.pop("boden", boden)
            kennung = f"{name}.{platz}" if f == boden else f"{name}.{f}.{platz}"
            werte = dict(
                kennung=kennung, art="fund", zeit=bis, platz=Platz(kasten, f, 1, platz),
                neu=f"E-{kennung}", buch=werk, aufnahme=name, ganzer_kasten=ganzer,
                ruecken=f"bild-{kennung}", rang=float(platz)) | r
            ergebnis.append(Sichtung(**werte))
        return ergebnis

    def scan(self, name: str, stunde: float, isbn: str, *, kasten="K01", boden=None, titel=None,
             **mehr) -> list[Sichtung]:
        return [Sichtung(
            kennung=name, art="scan", zeit=zeit(stunde), platz=Platz(kasten, boden), neu=f"E-{name}",
            buch=buch(titel), isbns=frozenset([isbn]), fest=isbn, **mehr)]

    # --- Ein Lauf ---

    def lauf(self, sichtungen=(), *, antworten=None, trennungen=(), zugeordnet_um=None):
        offene = [self.sichtungen[k] for k, z in self.zeilen.items() if z.entscheidung == "frage"]
        offene = [replace_gruppe(s, FRAGE + self.zeilen[s.kennung].frage) for s in offene]
        self.sichtungen |= {s.kennung: s for s in sichtungen}
        umfeld = Umfeld(
            wohnungen=self.wohnungen, aufnahmen=self.aufnahmen,
            durchgang=durchgaenge(self.aufnahmen.values(), PAUSE),
            ohne_beleg=frozenset(self.ohne_beleg), vergleiche=self._vergleiche,
            wartet=lambda s: s.kennung in self.wartet,
            fragekennung=lambda s: f"F-{s}", umstellkennung=lambda s: f"U-{s}",
            trennkennung=lambda u: f"T-{u}", zugeordnet_um=zugeordnet_um, aehnlich_ab=0.8)
        ergebnis, self.buecher = entscheiden(
            sichtungen, self.buecher, self.zeilen, umfeld, offene=offene, antworten=antworten,
            trennungen=trennungen)
        self.zeilen, self.fragen = ergebnis.zeilen, ergebnis.fragen
        return ergebnis

    def _vergleiche(self, alt, neu):
        self.verglichen.append((alt, neu))
        return self.urteile.get((alt, neu), self.urteil)

    # --- Nachsehen ---

    def wo(self, kennung: str) -> str:
        """Das Exemplar einer Sichtung."""
        return self.zeilen[kennung].exemplar

    def platz(self, exemplar: str) -> tuple:
        p = self.buecher[exemplar].platz
        return p.kasten, p.boden


def replace_gruppe(s: Sichtung, gruppe: str) -> Sichtung:
    from dataclasses import replace

    return replace(s, gruppe=gruppe)
