"""Mehrere Sammlungen, je eine mit eigenem Geräteschlüssel und eigener Sitzung.

Gescannt wird in die **aktive**. Was für eine andere wartet, sendet nur deren Sitzung mit ihrem
Schlüssel: Die Warteschlange ist gemeinsam, jede Sitzung sieht darin nur das Ihre.
"""
import threading

from .sitzung import Sitzung, SitzungsFehler
from .warteschlange import Warteschlange


class Sammlungen:
    def __init__(self, sitzungen: list[Sitzung], schlange: Warteschlange,
                 neues: threading.Event | None = None):
        self.sitzungen, self._schlange = list(sitzungen), schlange
        self.neues = neues or sitzungen[0].neues  # alle Sitzungen teilen es sich
        self._gewaehlt: int | None = None

    @property
    def nummer(self) -> int:
        """Welche aktiv ist. Solange niemand gewählt hat: die zuletzt gewählte, sonst die erste."""
        if self._gewaehlt is not None:
            return self._gewaehlt
        zuletzt = self._schlange.gemerkt("sammlung")
        return next((n for n, s in enumerate(self.sitzungen)
                     if s.sammlung and s.sammlung["kennung"] == zuletzt), 0)

    @property
    def aktiv(self) -> Sitzung:
        return self.sitzungen[self.nummer]

    def wechsle(self, nummer: int) -> None:
        """Nur zwischen zwei Scans: Die Kamera ist dann aus."""
        if not 0 <= nummer < len(self.sitzungen):
            raise SitzungsFehler("Diese Sammlung gibt es nicht.")
        self.aktiv.zur_wahl()
        self._gewaehlt = nummer
        self.aktiv.zur_wahl()
        if sammlung := self.aktiv.sammlung:
            self._schlange.merke("sammlung", sammlung["kennung"])

    def pruefe(self, kennung: str) -> None:
        """Eine Seite, die noch eine andere Sammlung zeigt, ändert nichts an der aktiven."""
        aktiv = self.aktiv.sammlung
        if aktiv is None or aktiv["kennung"] != kennung:
            raise SitzungsFehler("Inzwischen ist eine andere Sammlung gewählt. Noch einmal antippen.")

    def halte_fest(self) -> None:
        """Beim ersten Scan: Von selbst wechselt danach nichts mehr."""
        self._gewaehlt = self.nummer
        if sammlung := self.aktiv.sammlung:
            self._schlange.merke("sammlung", sammlung["kennung"])

    # Was vor der Kamera liegt, gehört der aktiven

    def lies(self, isbn: str) -> None:
        self.aktiv.lies(isbn)

    def liegt_noch(self, isbn: str) -> None:
        self.aktiv.liegt_noch(isbn)

    def auswahl(self, isbns: frozenset[str], buch: object = None, ersetzt: frozenset[str] = frozenset()) -> None:
        self.aktiv.auswahl(isbns, buch, ersetzt)

    def heft(self, kennzeichen) -> None:
        self.aktiv.heft(kennzeichen)

    def heft_mit_isbn(self, kennzeichen) -> None:
        self.aktiv.heft_mit_isbn(kennzeichen)

    # Senden

    def auffrischen(self) -> None:
        for sitzung in self.sitzungen:
            try:
                sitzung.auffrischen()
            except Exception as fehler:  # eine Sammlung hält die anderen nicht auf
                print(f"Senden: {type(fehler).__name__}", flush=True)

    def sende(self) -> None:
        for sitzung in self.sitzungen:
            sitzung.sende()

    # Was wartet

    def _fremd(self, eintraege: list[dict]) -> list[dict]:
        """Was zu keinem Schlüssel gehört. Solange eine Sammlung unbekannt ist, weiß das niemand."""
        bekannt = [s.herkunft for s in self.sitzungen]
        if None in bekannt:
            return []
        return [e for e in eintraege if (e.get("sammlung"), e.get("datenbestand")) not in bekannt]

    def rest(self) -> dict:
        """Was beim Beenden noch liegt, über alle Sammlungen."""
        alle = self._schlange.offen()
        fremd = self._fremd(alle)
        hier = [e for e in alle if e not in fremd]
        senden = sum(bool(e["ereignis"]) for e in hier)
        rest = {"wartend": senden, "zweifel": len(hier) - senden, "fremd": len(fremd)}
        if auswahl := sum(not e["ereignis"] and bool(e.get("isbns")) for e in hier):
            rest["auswahl"] = auswahl
        return rest

    # Anzeige

    def ansicht(self) -> dict:
        nummer = self.nummer
        return {
            **self.sitzungen[nummer].ansicht(),
            "fremd": len(self._fremd(self._schlange.offen())),
            "sammlungen": [{"nummer": n, "name": s.sammlung and s.sammlung["name"], "aktiv": n == nummer}
                           for n, s in enumerate(self.sitzungen)],
        }

    def gemerkt(self, name: str):
        return self._schlange.gemerkt(name)

    def merke(self, name: str, wert) -> None:
        self._schlange.merke(name, wert)
