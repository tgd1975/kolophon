"""Ein Serien-Scan: Kasten wählen, Buch für Buch lesen, am Schluss die Zweifel klären.

Was zu welchem Buch gehört, sagt `core`. Hier liegt der Ablauf: jeder bestätigte Scan und jeder
Zweifel sofort in der Warteschlange, Senden, und was schon gescannt, aber noch nicht verarbeitet ist.
"""
import itertools
import threading
import uuid
from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime

import kolophon_contracts as vertrag
from kolophon_core.serienscan import Art, Kastenbuch, Zuordnung, zuordnen

from .bestand import Bestand, Boxbuch
from .server import NichtErreichbar, Server, ServerFehler
from .warteschlange import Warteschlange

# contracts/README.md, „Ablehnung“: Nur diese Gründe nehmen ein Ereignis aus der Warteschlange
_ENDGUELTIG = frozenset({"schema", "inhalt_abweichend", "zweck_falsch", "vorgemerkt", "isbn_ungueltig"})
_JE_STAPEL = 500
_FEHLER = {
    401: "Der Geräteschlüssel gilt nicht.",
    503: "Der Server ist noch nicht bereit.",
}


class SitzungsFehler(Exception):
    """Eine Eingabe, die nicht zum Stand passt. Die Meldung ist für den Menschen."""


def _server_meldung(fehler: Exception) -> str:
    if isinstance(fehler, NichtErreichbar):
        return "Server nicht erreichbar. Gescanntes wartet und geht später hinaus."
    return _FEHLER.get(fehler.status, f"Der Server antwortet mit einem Fehler ({fehler.status}).")


class Sitzung:
    def __init__(self, server: Server, warteschlange: Warteschlange, *,
                 nachschlagen: Callable[[str], list[dict]] | None = None,
                 hintergrund: Callable[[Callable], object] | None = None,
                 uhr: Callable[[], datetime] = lambda: datetime.now(UTC),
                 neue_kennung: Callable[[], str] = lambda: str(uuid.uuid4())):
        self.server, self._schlange = server, warteschlange
        self._nachschlagen, self._uhr, self._neue_kennung = nachschlagen, uhr, neue_kennung
        self._hintergrund = hintergrund or ThreadPoolExecutor(max_workers=1).submit
        self._sperre, self._sendesperre = threading.RLock(), threading.Lock()
        self.neues = threading.Event()  # es gibt etwas zu senden
        self._info: dict | None = None
        self._bestand: Bestand | None = None
        self.phase = "wahl"
        self._kasten: tuple[str, str | None] | None = None
        self._meldungen: deque[dict] = deque(maxlen=20)
        self._nummern = itertools.count(1)
        self._server_hinweis: str | None = None
        # Die Seite fragt mehrmals je Sekunde; Titelvergleiche werden nur bei Änderungen neu gerechnet
        self._vorschlaege: dict[tuple, Zuordnung] = {}

    # Server

    def verbinde(self) -> bool:
        """Den Bestand neu holen. False: Der Server gibt ihn gerade nicht her."""
        try:
            info = self.server.info()
            bestand = Bestand(self.server.aenderungen(), self.server.rueckmeldungen())
        except (NichtErreichbar, ServerFehler) as fehler:
            with self._sperre:
                self._server_hinweis = _server_meldung(fehler)
            return False
        with self._sperre:
            self._info, self._bestand, self._server_hinweis = info, bestand, None
            self._vorschlaege.clear()
            self._vergiss_angekommenes()
        return True

    def auffrischen(self) -> None:
        """Für den Faden nebenher: senden, und nach einer Störung wieder nachsehen."""
        if self._info is None:
            if not self.verbinde():
                return
        self.sende()
        if self._server_hinweis and not self._zu_senden():
            self.verbinde()

    def sende(self) -> None:
        with self._sendesperre:
            with self._sperre:
                offen = self._zu_senden()
            spaeter = None
            for block in itertools.batched(offen, _JE_STAPEL):
                try:
                    ergebnisse = self.server.ereignisse([e["ereignis"] for e in block])
                except (NichtErreichbar, ServerFehler) as fehler:
                    with self._sperre:
                        self._server_hinweis = _server_meldung(fehler)
                    return
                with self._sperre:
                    for r in ergebnisse:
                        spaeter = self._ergebnis(block[r["stelle"]], r) or spaeter
            if offen:
                with self._sperre:
                    self._server_hinweis = spaeter

    def _ergebnis(self, eintrag: dict, r: dict) -> str | None:
        """Zurück: die Ursache, wenn das Ereignis später noch einmal gesendet wird."""
        if r["ergebnis"] in ("angenommen", "bekannt"):
            self._schlange.erledigt(eintrag["kennung"])
            return None
        meldung = r.get("meldung") or f"Abgelehnt: {r.get('grund')}"
        self._schlange.lege({**eintrag, "fehler": meldung})
        if r.get("grund") in _ENDGUELTIG:
            self._schlange.erledigt(eintrag["kennung"], abgelehnt=True)
            return None
        return meldung

    # Warteschlange

    def _hiesig(self, eintraege: list[dict]) -> list[dict]:
        """Nur die dieser Sammlung und dieses Bestands."""
        if self._info is None:
            return []
        hier = (self._info["sammlung"]["kennung"], self._info["datenbestand"])
        return [e for e in eintraege if (e.get("sammlung"), e.get("datenbestand")) == hier]

    def _zu_senden(self) -> list[dict]:
        return [e for e in self._hiesig(self._schlange.offen()) if e["ereignis"]]

    def _zweifel(self, kasten: tuple | None = None) -> list[dict]:
        return [e for e in self._hiesig(self._schlange.offen())
                if not e["ereignis"] and (kasten is None or (e["kasten"], e["raum"]) == kasten)]

    def _eintrag(self, isbn: str | None, kasten: tuple, grund: str | None = None) -> dict:
        return {
            "kennung": self._neue_kennung(), "angelegt": self._jetzt(),
            "sammlung": self._info["sammlung"]["kennung"], "datenbestand": self._info["datenbestand"],
            "kasten": kasten[0], "raum": kasten[1], "isbn": isbn, "grund": grund,
            "angaben": [], "ereignis": None, "fehler": None,
        }

    def _jetzt(self) -> str:
        return self._uhr().astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    def _ereignis(self, eintrag: dict, art: str, daten: dict) -> None:
        ereignis = {
            "kennung": eintrag["kennung"], "geraet": self._schlange.geraet(), "zeitpunkt": self._jetzt(),
            "sammlung": eintrag["sammlung"], "art": art, "daten": daten,
        }
        vertrag.pruefe("ereignisse/ereignis", ereignis)
        self._schlange.lege({**eintrag, "ereignis": ereignis, "grund": None})
        self.neues.set()

    def _vergiss_angekommenes(self) -> None:
        for e in self._hiesig(self._schlange.gesendet()):
            art, daten = e["ereignis"]["art"], e["ereignis"]["daten"]
            buch = self._bestand.exemplare.get(daten.get("exemplar"), {})
            if art == "ausgabe_bestaetigt":
                da = buch.get("ausgabe") == daten["ausgabe"] and buch.get("bestaetigt")
            elif "exemplar" in daten:
                da = buch.get("isbn_gescannt") == daten["isbn"]
            else:
                da = any(x["isbn_gescannt"] == daten["isbn"]
                         and x["standort"]["kasten"] == daten["standort"]["kasten"]
                         for x in self._bestand.exemplare.values())
            if da:
                self._schlange.vergiss(e["kennung"])

    # Bücher

    def _buecher(self, kasten: tuple) -> dict[str, Boxbuch]:
        """Der Bestand des Servers, darüber das hier Gescannte und Gewählte."""
        buecher = {b.buch.exemplar: b for b in self._bestand.buecher(*kasten)}
        eintraege = self._hiesig(self._schlange.gesendet()) + self._hiesig(self._schlange.offen())
        for e in sorted(eintraege, key=lambda e: e["angelegt"]):
            if not (ereignis := e["ereignis"]):
                continue
            art, daten = ereignis["art"], ereignis["daten"]
            if b := buecher.get(daten.get("exemplar")):
                if art == "isbn_gescannt":
                    buecher[daten["exemplar"]] = replace(b, buch=replace(b.buch, gescannt=daten["isbn"]))
                elif art == "ausgabe_bestaetigt":
                    isbn = self._bestand.isbn_der_ausgabe(daten["ausgabe"])
                    buecher[daten["exemplar"]] = replace(
                        b, gewaehlt=daten["ausgabe"], vorschlaege=(),
                        buch=replace(b.buch, isbn=isbn, ausgaben=frozenset()))
            elif "standort" in daten and (e["kasten"], e["raum"]) == kasten:
                titel, autor = self._laut_katalog(e)
                kennung = f"neu:{e['kennung']}"
                buecher[kennung] = Boxbuch(
                    Kastenbuch(kennung, daten["standort"], gescannt=daten["isbn"]),
                    titel=titel, autor=autor, neu=True)
        return buecher

    @staticmethod
    def _laut_katalog(eintrag: dict) -> tuple[str | None, str | None]:
        angabe = next(iter(eintrag.get("angaben") or ()), {})
        return angabe.get("titel"), "; ".join(angabe.get("autoren") or ()) or None

    # Ablauf

    def waehle(self, kasten: str, raum: str | None) -> None:
        with self._sperre:
            if self._bestand is None or (kasten, raum) not in self._bestand.kaesten():
                raise SitzungsFehler("Diesen Kasten gibt es nicht.")
            self._kasten, self.phase = (kasten, raum), "scannen"
            self._meldungen.clear()
        self._schlange.merke("kasten", [kasten, raum])

    def fertig(self) -> None:
        with self._sperre:
            if self._kasten:
                self.phase = "abschluss"

    def weiter(self) -> None:
        with self._sperre:
            if self._kasten:
                self.phase = "scannen"

    def zur_wahl(self) -> None:
        with self._sperre:
            self._kasten, self.phase = None, "wahl"

    def _melde(self, ton: str | None, kopf: str, isbn: str, buch: Boxbuch | None = None) -> None:
        self._meldungen.append({
            "nummer": next(self._nummern), "ton": ton, "kopf": kopf, "isbn": isbn,
            **(_ansicht(buch) if buch else {}),
        })

    def lies(self, isbn: str) -> None:
        """Eine ISBN ist vor der Kamera: zuordnen, vormerken oder fragen."""
        with self._sperre:
            if self.phase != "scannen":
                return
            kasten = self._kasten
            if any(z["isbn"] == isbn for z in self._zweifel(kasten)):
                self._melde("schon", "Steht schon bei den Zweifeln", isbn)
                return
            buecher = self._buecher(kasten)
            z = zuordnen(isbn, [b.buch for b in buecher.values()])
            if z.art == Art.EINDEUTIG:
                self._ereignis(self._eintrag(isbn, kasten), "isbn_gescannt",
                               {"isbn": isbn, "exemplar": z.exemplar})
                self._melde("ok", "Gescannt", isbn, buecher[z.exemplar])
            elif z.art == Art.SCHON_GESCANNT:
                kopf = "Schon gescannt"
                if z.kandidaten:
                    self._schlange.lege(self._eintrag(isbn, kasten, "zweites"))
                    kopf = "Schon gescannt – noch eines? Frage am Schluss"
                self._melde("schon", kopf, isbn, buecher[z.exemplar])
            else:
                eintrag = self._eintrag(isbn, kasten, "mehrere" if z.kandidaten else "keines")
                self._schlange.lege(eintrag)
                if not z.kandidaten and self._lohnt_nachschlagen(isbn, buecher.values()):
                    self._melde(None, "Schlage den Titel nach …", isbn)
                    self._hintergrund(lambda: self._nachgeschlagen(eintrag["kennung"]))
                else:
                    self._melde("zweifel", "Zweifel – Frage am Schluss", isbn)

    def _lohnt_nachschlagen(self, isbn: str, buecher) -> bool:
        """Nur, wenn keine ISBN passt und es ein Buch mit Titel zum Vergleichen gibt."""
        return (self._nachschlagen is not None
                and not any(b.buch.isbn == isbn or isbn in b.buch.ausgaben for b in buecher)
                and any(b.buch.titel and b.buch.gescannt is None for b in buecher))

    def _offener_zweifel(self, kennung: str) -> dict | None:
        return next((z for z in self._zweifel() if z["kennung"] == kennung), None)

    def _nachgeschlagen(self, kennung: str) -> None:
        with self._sperre:
            eintrag = self._offener_zweifel(kennung)
        if eintrag is None:
            return
        try:
            angaben = self._nachschlagen(eintrag["isbn"])
        except Exception as fehler:  # dann bleibt es beim Zweifel
            print(f"Katalog: {type(fehler).__name__}", flush=True)
            angaben = []
        with self._sperre:
            if (eintrag := self._offener_zweifel(kennung)) is None:
                return  # inzwischen geklärt oder verworfen
            isbn = eintrag["isbn"]
            buecher = self._buecher((eintrag["kasten"], eintrag["raum"]))
            z = zuordnen(isbn, [b.buch for b in buecher.values()], angaben)
            eintrag["angaben"] = angaben
            if z.art == Art.EINDEUTIG:
                self._ereignis(eintrag, "isbn_gescannt", {"isbn": isbn, "exemplar": z.exemplar})
                self._melde("ok", "Gescannt", isbn, buecher[z.exemplar])
            else:
                self._schlange.lege({**eintrag, "grund": "mehrere" if z.kandidaten else "keines"})
                self._melde("zweifel", "Zweifel – Frage am Schluss", isbn)

    def klaere(self, kennung: str, wahl: str, exemplar: str | None = None) -> None:
        """`wahl`: „exemplar“, „neu“ oder „verwerfen“."""
        with self._sperre:
            eintrag = self._offener_zweifel(kennung)
            if eintrag is None or (eintrag["kasten"], eintrag["raum"]) != self._kasten:
                raise SitzungsFehler("Diesen Zweifel gibt es nicht mehr.")
            if wahl == "verwerfen":
                self._schlange.entferne(kennung)
                return
            if wahl == "neu":
                standort = {"kasten": eintrag["kasten"]}
                if eintrag["raum"]:
                    standort["raum"] = eintrag["raum"]
                daten = {"isbn": eintrag["isbn"], "standort": standort}
            elif wahl == "exemplar":
                b = self._buecher(self._kasten).get(exemplar)
                if b is None or b.neu or b.buch.gescannt is not None:
                    raise SitzungsFehler("Dieses Buch steht nicht zur Wahl.")
                daten = {"isbn": eintrag["isbn"], "exemplar": exemplar}
            else:
                raise SitzungsFehler("Unbekannte Wahl.")
            self._ereignis(eintrag, "isbn_gescannt", daten)

    def waehle_ausgabe(self, exemplar: str, ausgabe: str) -> None:
        """Für Bücher ohne lesbare ISBN. Als gescannt gilt das Buch damit nicht."""
        with self._sperre:
            b = self._buecher(self._kasten).get(exemplar) if self._kasten else None
            if b is None or ausgabe not in {v["ausgabe"] for v in b.vorschlaege}:
                raise SitzungsFehler("Diese Ausgabe steht nicht zur Wahl.")
            self._ereignis(self._eintrag(None, self._kasten), "ausgabe_bestaetigt",
                           {"exemplar": exemplar, "ausgabe": ausgabe})

    # Anzeige

    def gemerkt(self, name: str):
        return self._schlange.gemerkt(name)

    def merke(self, name: str, wert) -> None:
        self._schlange.merke(name, wert)

    def ansicht(self) -> dict:
        with self._sperre:
            ergebnis = {
                "phase": self.phase, "sammlung": self._info and self._info["sammlung"],
                "server_hinweis": self._server_hinweis, "meldungen": list(self._meldungen),
                "kaesten": [], "kasten": None, "zaehler": None, "zweifel": [], "ohne_scan": [],
                "gemerkter_kasten": self._schlange.gemerkt("kasten"),
                "abgelehnt": [{"isbn": e["isbn"], "meldung": e["fehler"]}
                              for e in self._hiesig(self._schlange.abgelehnt())],
                "wartend": len(self._zu_senden()),
            }
            if self._bestand is None:
                return ergebnis
            if self._kasten is None:
                ergebnis["kaesten"] = [self._kurz(k) for k in self._bestand.kaesten()]
                return ergebnis
            buecher = self._buecher(self._kasten)
            ohne = [b for b in buecher.values() if b.buch.gescannt is None]
            zweifel = self._zweifel(self._kasten)
            ergebnis["kasten"] = {"kasten": self._kasten[0], "raum": self._kasten[1]}
            ergebnis["zaehler"] = {
                "gescannt": len(buecher) - len(ohne), "buecher": sum(not b.neu for b in buecher.values()),
                "zweifel": len(zweifel), "wartend": ergebnis["wartend"]}
            ergebnis["zweifel"] = [self._frage(z, buecher, ohne) for z in zweifel]
            if self.phase == "abschluss":
                ergebnis["ohne_scan"] = [_ansicht(b) for b in ohne]
            return ergebnis

    def _kurz(self, kasten: tuple) -> dict:
        buecher = self._buecher(kasten)
        return {
            "kasten": kasten[0], "raum": kasten[1],
            "buecher": sum(not b.neu for b in buecher.values()),
            "ohne_scan": sum(b.buch.gescannt is None for b in buecher.values()),
            "zweifel": len(self._zweifel(kasten)),
        }

    def _frage(self, eintrag: dict, buecher: dict[str, Boxbuch], ohne: list[Boxbuch]) -> dict:
        """Ein Zweifel mit den Büchern, die in Frage kommen, und allen übrigen ohne Scan."""
        stand = (eintrag["kennung"], bool(eintrag["angaben"]),
                 tuple((b.buch.exemplar, b.buch.gescannt, b.buch.isbn) for b in buecher.values()))
        if (z := self._vorschlaege.get(stand)) is None:
            if len(self._vorschlaege) > 200:
                self._vorschlaege.clear()
            z = self._vorschlaege[stand] = zuordnen(
                eintrag["isbn"], [b.buch for b in buecher.values()], eintrag["angaben"])
        titel, autor = self._laut_katalog(eintrag)
        return {
            "kennung": eintrag["kennung"], "isbn": eintrag["isbn"], "grund": eintrag["grund"],
            "titel": titel, "autor": autor,
            "kandidaten": [_ansicht(buecher[x]) for x in z.kandidaten],
            "weitere": [_ansicht(b) for b in ohne
                        if b.buch.exemplar not in z.kandidaten and not b.neu],
        }


def _ansicht(b: Boxbuch) -> dict:
    ort = b.buch.standort
    return {
        "exemplar": b.buch.exemplar, "titel": b.titel, "autor": b.autor, "bild": b.bild,
        "boden": ort.get("boden"), "reihe": ort.get("reihe"), "position": ort.get("position"),
        "gewaehlt": b.gewaehlt,
        "vorschlaege": [
            {n: v.get(n) for n in ("ausgabe", "titel", "autoren", "verlag", "auflage",
                                   "erscheinungsjahr", "isbn")}
            for v in b.vorschlaege],
    }
