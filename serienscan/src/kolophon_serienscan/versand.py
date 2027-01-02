"""Server und Warteschlange: Bestand holen, Ereignisse senden, Angekommenes vergessen."""
import itertools
import threading

from . import abgleich
from .bestand import Bestand
from .server import NichtErreichbar, Server, ServerFehler
from .warteschlange import Warteschlange

# contracts/README.md, „Ablehnung“: Nur diese Gründe nehmen ein Ereignis aus der Warteschlange
_ENDGUELTIG = frozenset({"schema", "inhalt_abweichend", "zweck_falsch", "vorgemerkt", "isbn_ungueltig"})
_JE_STAPEL = 500
_FEHLER = {
    401: "Der Geräteschlüssel gilt nicht.",
    503: "Der Server ist noch nicht bereit.",
}


def _meldung(fehler: Exception) -> str:
    if isinstance(fehler, NichtErreichbar):
        return "Server nicht erreichbar. Gescanntes wartet und geht später hinaus."
    return _FEHLER.get(fehler.status, f"Der Server antwortet mit einem Fehler ({fehler.status}).")


class Versand:
    def __init__(self, server: Server, schlange: Warteschlange, sperre, jetzt):
        """`sperre`: dieselbe wie im Ablauf, denn beide schreiben in die Warteschlange.
        `jetzt`: die eigene Zeit, falls dem Server einmal der Kopf `Date` fehlt."""
        self.server, self.schlange, self._sperre, self._jetzt = server, schlange, sperre, jetzt
        self._sendesperre = threading.Lock()
        self.neues = threading.Event()  # es gibt etwas zu senden
        self.info: dict | None = None
        self.bestand: Bestand | None = None
        self.hinweis: str | None = None

    def verbinde(self) -> bool:
        """Den Bestand neu holen. False: Der Server gibt ihn gerade nicht her."""
        try:
            # Erst der Stand, dann die Daten: So ist der Stand nie jünger als das, was er beschreibt
            info = self.server.info()
            bestand = Bestand(self.server.aenderungen(), self.server.rueckmeldungen())
        except (NichtErreichbar, ServerFehler) as fehler:
            with self._sperre:
                self.hinweis = _meldung(fehler)
            return False
        with self._sperre:
            self.info, self.bestand, self.hinweis = info, bestand, None
            for eintrag in self.gesendet():
                if abgleich.angekommen(bestand, info["stand"], eintrag):
                    self.schlange.vergiss(eintrag["kennung"])
        return True

    # Warteschlange

    def hiesig(self, eintraege: list[dict]) -> list[dict]:
        """Nur die dieser Sammlung und dieses Bestands."""
        if self.info is None:
            return []
        hier = (self.info["sammlung"]["kennung"], self.info["datenbestand"])
        return [e for e in eintraege if (e.get("sammlung"), e.get("datenbestand")) == hier]

    def offen(self) -> list[dict]:
        return self.hiesig(self.schlange.offen())

    def gesendet(self) -> list[dict]:
        return self.hiesig(self.schlange.gesendet())

    def hefte(self) -> list[dict]:
        return self.hiesig(self.schlange.hefte())

    def zu_senden(self) -> list[dict]:
        return [e for e in self.offen() if e["ereignis"]]

    def rest(self) -> dict:
        """Was noch nicht hinaus ist. Ohne Server weiß niemand, was davon hierher gehört: alles."""
        alle = self.schlange.offen()
        hier = alle if self.info is None else self.offen()
        senden = sum(bool(e["ereignis"]) for e in hier)
        rest = {"wartend": senden, "zweifel": len(hier) - senden, "fremd": len(alle) - len(hier)}
        if auswahl := sum(not e["ereignis"] and bool(e.get("isbns")) for e in hier):
            rest["auswahl"] = auswahl  # sie zählen bei den Zweifeln mit
        return rest

    # Senden

    def sende(self) -> None:
        with self._sendesperre:
            with self._sperre:
                offen = self.zu_senden()
            spaeter = None
            for block in itertools.batched(offen, _JE_STAPEL):
                try:
                    ergebnisse, annahme = self.server.ereignisse([e["ereignis"] for e in block])
                except (NichtErreichbar, ServerFehler) as fehler:
                    with self._sperre:
                        self.hinweis = _meldung(fehler)
                    return
                with self._sperre:
                    for r in ergebnisse:
                        spaeter = self._ergebnis(block[r["stelle"]], r, annahme) or spaeter
            if offen:
                with self._sperre:
                    self.hinweis = spaeter

    def _ergebnis(self, eintrag: dict, r: dict, annahme: str | None) -> str | None:
        """Zurück: die Ursache, wenn das Ereignis später noch einmal gesendet wird."""
        if r["ergebnis"] in ("angenommen", "bekannt"):
            self.schlange.lege({**eintrag, "angenommen": annahme or self._jetzt(), "fehler": None})
            self.schlange.erledigt(eintrag["kennung"])
            return None
        meldung = r.get("meldung") or f"Abgelehnt: {r.get('grund')}"
        self.schlange.lege({**eintrag, "fehler": meldung})
        if r.get("grund") in _ENDGUELTIG:
            self.schlange.erledigt(eintrag["kennung"], abgelehnt=True)
            return None
        return meldung
