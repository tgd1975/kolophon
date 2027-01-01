"""Ein Serien-Scan: Kasten wählen, Buch für Buch lesen, am Schluss die Zweifel klären.

Was zu welchem Buch gehört, sagt `core`. Hier liegt der Ablauf: jeder bestätigte Scan und jeder
Zweifel steht sofort in der Warteschlange. Senden und Abgleich: `versand` und `abgleich`.
"""
import itertools
import threading
import uuid
from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import kolophon_contracts as vertrag
from kolophon_core.serienscan import Art, Zuordnung, zuordnen

from . import abgleich, anzeige
from .bestand import Boxbuch
from .server import Server
from .versand import Versand
from .warteschlange import Warteschlange


class SitzungsFehler(Exception):
    """Eine Eingabe, die nicht zum Stand passt. Die Meldung ist für den Menschen."""


class Sitzung:
    def __init__(self, server: Server, warteschlange: Warteschlange, *,
                 nachschlagen: Callable[[str], list[dict]] | None = None,
                 hintergrund: Callable[[Callable], object] | None = None,
                 uhr: Callable[[], datetime] = lambda: datetime.now(UTC),
                 neue_kennung: Callable[[], str] = lambda: str(uuid.uuid4())):
        self.server = server
        self._nachschlagen, self._uhr, self._neue_kennung = nachschlagen, uhr, neue_kennung
        self._sperre = threading.RLock()
        self._versand = Versand(server, warteschlange, self._sperre, self._jetzt)
        self._schlange = warteschlange
        self.neues = self._versand.neues
        self._hintergrund = hintergrund or ThreadPoolExecutor(max_workers=1).submit
        self.phase = "wahl"
        self._kasten: abgleich.Kasten | None = None
        self._meldungen: deque[dict] = deque(maxlen=20)
        self._nummern = itertools.count(1)
        # Die Seite fragt mehrmals je Sekunde; Titelvergleiche werden nur bei Änderungen neu gerechnet
        self._vorschlaege: dict[tuple, Zuordnung] = {}

    # Server

    def verbinde(self) -> bool:
        if not self._versand.verbinde():
            return False
        with self._sperre:
            self._vorschlaege.clear()
        return True

    def sende(self) -> None:
        self._versand.sende()

    def auffrischen(self) -> None:
        """Für den Faden nebenher: senden, und nach einer Störung wieder nachsehen."""
        if self._versand.info is None and not self.verbinde():
            return
        self.sende()
        if self._versand.hinweis and not self._versand.zu_senden():
            self.verbinde()

    def rest(self) -> dict:
        """Wie viel noch wartet: für die Schlussmeldung."""
        with self._sperre:
            return self._versand.rest()

    # Bücher

    def _buecher(self, kasten: abgleich.Kasten) -> dict[str, Boxbuch]:
        eintraege = self._versand.gesendet() + self._versand.offen()
        return abgleich.buecher(self._versand.bestand, eintraege, kasten)

    def _zweifel(self, kasten: abgleich.Kasten) -> list[dict]:
        return [e for e in self._versand.offen()
                if not e["ereignis"] and abgleich.im_eintrag(e, kasten)]

    def _kaesten(self) -> list[abgleich.Kasten]:
        wartendes = self._versand.offen() + [
            e for e in self._versand.gesendet() if abgleich.ist_neues_buch(e)]
        return abgleich.kaesten(self._versand.bestand, wartendes)

    # Einträge

    def _eintrag(self, isbn: str | None, grund: str | None = None) -> dict:
        info = self._versand.info
        return {
            "kennung": self._neue_kennung(), "angelegt": self._jetzt(),
            "sammlung": info["sammlung"]["kennung"], "datenbestand": info["datenbestand"],
            "kasten": self._kasten[0], "raum": self._kasten[1], "isbn": isbn, "grund": grund,
            "angaben": [], "ereignis": None, "fehler": None,
        }

    def _jetzt(self) -> str:
        return self._uhr().astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    def _ereignis(self, eintrag: dict, art: str, daten: dict) -> None:
        ereignis = {
            "kennung": eintrag["kennung"], "geraet": self._schlange.geraet(), "zeitpunkt": self._jetzt(),
            "sammlung": eintrag["sammlung"], "art": art, "daten": daten,
        }
        try:
            vertrag.pruefe("ereignisse/ereignis", ereignis)
        except Exception:  # Die Meldung der Prüfung enthielte die Daten: sie geht nirgends hin
            raise SitzungsFehler("Passt nicht zum Vertrag und wird nicht gesendet.") from None
        self._schlange.lege({**eintrag, "ereignis": ereignis, "grund": None})
        self.neues.set()

    # Ablauf

    def waehle(self, kasten: str, raum: str | None) -> None:
        with self._sperre:
            if self._versand.bestand is None or (kasten, raum) not in self._kaesten():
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

    def _melde(self, ton: str | None, kopf: str, isbn: str, buch: Boxbuch | None = None,
               eintrag: dict | None = None) -> None:
        katalog = abgleich.laut_katalog(eintrag) if eintrag else ()
        self._meldungen.append({
            "nummer": next(self._nummern), "ton": ton, "kopf": kopf, "isbn": isbn,
            "katalog": " – ".join(filter(None, katalog)) or None,
            **(anzeige.buch(buch) if buch else {}),
        })

    def _scan(self, eintrag: dict, isbn: str, exemplar: str, buch: Boxbuch, laut: bool = True) -> None:
        """Der eindeutige Fall. Passt er nicht zum Vertrag, wird das gemeldet, nicht geworfen."""
        try:
            self._ereignis(eintrag, "isbn_gescannt", {"isbn": isbn, "exemplar": exemplar})
        except SitzungsFehler as fehler:
            ton, kopf, buch = "zweifel", str(fehler), None
        else:
            ton, kopf = "ok", "Gescannt"
        if laut:
            self._melde(ton, kopf, isbn, buch)

    def lies(self, isbn: str) -> None:
        """Eine ISBN ist vor der Kamera: zuordnen, vormerken oder fragen."""
        with self._sperre:
            if self.phase != "scannen":
                return
            if any(z["isbn"] == isbn for z in self._zweifel(self._kasten)):
                self._melde("schon", "Steht schon bei den Zweifeln", isbn)
                return
            buecher = self._buecher(self._kasten)
            z = zuordnen(isbn, [b.buch for b in buecher.values()])
            if z.art == Art.EINDEUTIG:
                self._scan(self._eintrag(isbn), isbn, z.exemplar, buecher[z.exemplar])
            elif z.art == Art.SCHON_GESCANNT:
                kopf = "Schon gescannt"
                if z.kandidaten:
                    self._schlange.lege(self._eintrag(isbn, "zweites"))
                    kopf = "Schon gescannt – noch eines? Frage am Schluss"
                self._melde("schon", kopf, isbn, buecher[z.exemplar])
            else:
                eintrag = self._eintrag(isbn, "mehrere" if z.kandidaten else "keines")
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
        return next((e for e in self._versand.offen()
                     if not e["ereignis"] and e["kennung"] == kennung), None)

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
            # Ist inzwischen ein anderer Kasten dran, bleibt es still: Meldung und Ton gälten dem falschen
            hier = self._kasten is not None and abgleich.im_eintrag(eintrag, self._kasten)
            if z.art == Art.EINDEUTIG:
                self._scan(eintrag, isbn, z.exemplar, buecher[z.exemplar], laut=hier)
            else:
                self._schlange.lege({**eintrag, "grund": "mehrere" if z.kandidaten else "keines"})
                if hier:
                    self._melde("zweifel", "Zweifel – Frage am Schluss", isbn, eintrag=eintrag)

    # Am Schluss

    @staticmethod
    def _neu_moeglich(isbn: str, buecher: dict[str, Boxbuch]) -> bool:
        """Nicht, wenn ein Buch ohne Scan diese ISBN hat: Der Server ordnet den Scan ihm zu."""
        return not any(b.buch.isbn == isbn and b.buch.gescannt is None for b in buecher.values())

    def klaere(self, kennung: str, wahl: str, exemplar: str | None = None) -> None:
        """`wahl`: „exemplar“, „neu“ oder „verwerfen“."""
        with self._sperre:
            eintrag = self._offener_zweifel(kennung)
            if eintrag is None or not self._kasten or not abgleich.im_eintrag(eintrag, self._kasten):
                raise SitzungsFehler("Diesen Zweifel gibt es nicht mehr.")
            if wahl == "verwerfen":
                self._schlange.entferne(kennung)
                return
            isbn, buecher = eintrag["isbn"], self._buecher(self._kasten)
            if wahl == "neu":
                if not self._neu_moeglich(isbn, buecher):
                    raise SitzungsFehler("Ein Buch ohne Scan hat diese ISBN, der Server ordnet den Scan ihm zu.")
                standort = {"kasten": self._kasten[0]}
                if raum := eintrag["raum"] or self._kasten[1]:
                    standort["raum"] = raum
                eintrag["vorher"] = abgleich.erwartet(
                    self._versand.bestand, self._versand.gesendet() + self._versand.offen(),
                    isbn, standort)
                daten = {"isbn": isbn, "standort": standort}
            elif wahl == "exemplar":
                b = buecher.get(exemplar)
                if b is None or b.neu or b.buch.gescannt is not None:
                    raise SitzungsFehler("Dieses Buch steht nicht zur Wahl.")
                daten = {"isbn": isbn, "exemplar": exemplar}
            else:
                raise SitzungsFehler("Unbekannte Wahl.")
            self._ereignis(eintrag, "isbn_gescannt", daten)

    def waehle_ausgabe(self, exemplar: str, ausgabe: str) -> None:
        """Für Bücher ohne lesbare ISBN. Als gescannt gilt das Buch damit nicht."""
        with self._sperre:
            b = self._buecher(self._kasten).get(exemplar) if self._kasten else None
            if b is None or ausgabe not in {v["ausgabe"] for v in b.vorschlaege}:
                raise SitzungsFehler("Diese Ausgabe steht nicht zur Wahl.")
            if ausgabe != b.gewaehlt:
                self._ereignis(self._eintrag(None), "ausgabe_bestaetigt",
                               {"exemplar": exemplar, "ausgabe": ausgabe})

    def vergiss(self, kennung: str) -> None:
        """„Nicht mehr merken“: ein neues Buch, das der Server nicht anlegt."""
        with self._sperre:
            if not any(e["kennung"] == kennung for e in self._wartet_am_server()):
                raise SitzungsFehler("Das wartet nicht mehr.")
            self._schlange.vergiss(kennung)

    def _wartet_am_server(self) -> list[dict]:
        if self._versand.info is None:
            return []
        stand = self._versand.info["stand"]
        return [e for e in self._versand.gesendet() if abgleich.wartet_am_server(stand, e)]

    # Anzeige

    def gemerkt(self, name: str):
        return self._schlange.gemerkt(name)

    def merke(self, name: str, wert) -> None:
        self._schlange.merke(name, wert)

    def ansicht(self) -> dict:
        with self._sperre:
            rest = self._versand.rest()
            ergebnis = {
                "phase": self.phase,
                "sammlung": self._versand.info and self._versand.info["sammlung"],
                "server_hinweis": self._versand.hinweis, "meldungen": list(self._meldungen),
                "kaesten": [], "kasten": None, "zaehler": None, "zweifel": [], "ohne_scan": [],
                "wartet_am_server": [], "gemerkter_kasten": self._schlange.gemerkt("kasten"),
                "abgelehnt": [{"isbn": e["isbn"], "meldung": e["fehler"]}
                              for e in self._versand.hiesig(self._schlange.abgelehnt())],
                "wartend": rest["wartend"], "zweifel_offen": rest["zweifel"], "fremd": rest["fremd"],
            }
            if self._versand.bestand is None:
                return ergebnis
            if self._kasten is None:
                ergebnis["kaesten"] = [
                    anzeige.kasten(k, self._buecher(k), len(self._zweifel(k))) for k in self._kaesten()]
                return ergebnis
            buecher = self._buecher(self._kasten)
            ohne = [b for b in buecher.values() if b.buch.gescannt is None]
            zweifel = self._zweifel(self._kasten)
            ergebnis["kasten"] = {"kasten": self._kasten[0], "raum": self._kasten[1]}
            ergebnis["zaehler"] = {
                "gescannt": len(buecher) - len(ohne), "buecher": sum(not b.neu for b in buecher.values()),
                "zweifel": len(zweifel), "wartend": rest["wartend"]}
            ergebnis["zweifel"] = [self._frage(z, buecher, ohne) for z in zweifel]
            if self.phase == "abschluss":
                ergebnis["ohne_scan"] = [anzeige.buch(b) for b in ohne]
                ergebnis["wartet_am_server"] = [
                    anzeige.wartend(e) for e in self._wartet_am_server()
                    if abgleich.im_eintrag(e, self._kasten)]
            return ergebnis

    def _frage(self, eintrag: dict, buecher: dict[str, Boxbuch], ohne: list[Boxbuch]) -> dict:
        stand = (eintrag["kennung"], bool(eintrag["angaben"]),
                 tuple((b.buch.exemplar, b.buch.gescannt, b.buch.isbn) for b in buecher.values()))
        if (z := self._vorschlaege.get(stand)) is None:
            if len(self._vorschlaege) > 200:
                self._vorschlaege.clear()
            z = self._vorschlaege[stand] = zuordnen(
                eintrag["isbn"], [b.buch for b in buecher.values()], eintrag["angaben"])
        return anzeige.frage(eintrag, z, buecher, ohne, self._neu_moeglich(eintrag["isbn"], buecher))
