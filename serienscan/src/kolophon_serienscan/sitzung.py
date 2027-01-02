"""Ein Serien-Scan je Sammlung: Fach oder Kasten wählen, Buch für Buch lesen, am Schluss die Zweifel klären.

Was zu welchem Buch gehört, sagt `core`. Hier liegt der Ablauf: jeder bestätigte Scan und jeder
Zweifel steht sofort in der Warteschlange. Senden und Abgleich: `versand` und `abgleich`.

Ein Heft ohne ISBN ist kein Scan: Es steht in einer eigenen Liste, bis ein Mensch es abhakt oder
einem Buch zuordnet. Nur dann gehen Titel, Autor, Reihe und Nummer hinaus.

Gibt es einen Regalplan, wählt man ein Fach; `raum` wird dann weder gesendet noch verglichen. In einem
Kasten ohne fotografiertes Buch gibt es nichts zuzuordnen: Dort legt jede ISBN, die sonst nirgends in der
Sammlung steht, ein neues Buch an.

Ein Buch mit mehreren ISBN ist ein Zweifel mit `isbns` statt `isbn`. Er verschwindet nur durch Wahl oder
„Verwerfen“: Welches Buch vor der Kamera liegt, ist nie sicher genug, um selbst zu entscheiden.
"""
import itertools
import threading
import uuid
from collections import Counter, deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import kolophon_contracts as vertrag
from kolophon_core.hefte import Kennzeichen, ist_reclam_heft, reclam_isbn
from kolophon_core.serienscan import Art, Zuordnung, regalfolge, waehlbar_fuer_heft, zuordnen

from . import abgleich, anzeige, plan
from .bestand import Boxbuch
from .server import Server
from .versand import Versand, ist_plan
from .warteschlange import Warteschlange


class SitzungsFehler(Exception):
    """Eine Eingabe, die nicht zum Stand passt. Die Meldung ist für den Menschen."""


class Sitzung:
    def __init__(self, server: Server, warteschlange: Warteschlange, *,
                 nachschlagen: Callable[[str], list[dict]] | None = None,
                 reihenname: Callable[[str], str | None] | None = None,
                 hintergrund: Callable[[Callable], object] | None = None,
                 uhr: Callable[[], datetime] = lambda: datetime.now(UTC),
                 neue_kennung: Callable[[], str] = lambda: str(uuid.uuid4()),
                 sperre=None, neues: threading.Event | None = None):
        """`sperre` und `neues` teilen sich die Sitzungen mehrerer Sammlungen (`sammlungen`)."""
        self.server = server
        self._nachschlagen, self._uhr, self._neue_kennung = nachschlagen, uhr, neue_kennung
        self._reihenname = reihenname
        # Nur den Eintrag, den die letzte Meldung angelegt hat, darf eine ISBN zurücknehmen
        self._neues_heft: tuple[Kennzeichen, str] | None = None
        self._auswahl_jetzt: str | None = None  # die Frage zum Buch, das gerade vor der Kamera war
        self._buch_der_frage: dict[str, object] = {}  # je Frage das Buch laut Leser, nur bis zum Neustart
        self._nachgeholt = False  # fehlende Titel zu den Fragen, einmal je Start
        self._sperre = sperre or threading.RLock()
        self._versand = Versand(server, warteschlange, self._sperre, self._jetzt, neues)
        self._schlange = warteschlange
        self.neues = self._versand.neues
        self._hintergrund = hintergrund or ThreadPoolExecutor(max_workers=1).submit
        self.phase = "wahl"
        self._kasten: abgleich.Kasten | None = None
        self._fach: str | None = None  # der Boden, in den gescannt wird; ohne Plan keiner
        self._meldungen: deque[dict] = deque(maxlen=20)
        self._nummern = itertools.count(1)
        # Die Seite fragt mehrmals je Sekunde; Titelvergleiche werden nur bei Änderungen neu gerechnet
        self._vorschlaege: dict[tuple, Zuordnung] = {}
        self._heftkarten: dict[tuple, dict] = {}
        self._hole_nach()

    # Server

    def verbinde(self) -> bool:
        if not self._versand.verbinde():
            return False
        with self._sperre:
            self._vorschlaege.clear()
            self._heftkarten.clear()
            if not self._nachgeholt:
                self._nachgeholt = True
                self._hole_ausgaben_nach()
        return True

    def sende(self) -> None:
        self._hole_nach()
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

    @property
    def herkunft(self) -> tuple[str, str] | None:
        """Sammlung und Datenbestand, sobald der Server sie genannt hat."""
        return self._versand.herkunft

    @property
    def sammlung(self) -> dict | None:
        return self._versand.info and self._versand.info["sammlung"]

    # Regalplan

    def _eigene_plaene(self, eintraege: list[dict]) -> list[dict]:
        return [e["ereignis"] for e in eintraege if ist_plan(e)]

    def _regale(self) -> list[dict]:
        eigene = self._eigene_plaene(self._versand.gesendet() + self._versand.offen())
        return plan.geltend(self._versand.plan["regale"], eigene)

    def _vergeben(self) -> dict[str, set[str]]:
        wartendes = self._versand.offen() + self._versand.gesendet()
        abgelehnt = self._versand.hiesig(self._schlange.abgelehnt())
        standorte = self._versand.bestand.standorte() + [
            {"kasten": e["kasten"], "boden": e.get("boden")}
            for e in wartendes + self._versand.hefte() if e.get("kasten")]
        return plan.vergeben(self._versand.plan["vergeben"], standorte,
                             self._eigene_plaene(wartendes + abgelehnt))

    def speichere_regal(self, entwurf: dict, umstellen: bool = False) -> None:
        """Ein Regal anlegen oder neu beschreiben. Steht ein Kasten noch in einem anderen, nur mit
        `umstellen`, sonst `plan.Umstellen`."""
        if self._versand.bestand is None or not self._versand.kann_plan:
            raise SitzungsFehler("Dieser Server kennt keinen Regalplan.")
        self.verbinde()  # Was seither anderswo angelegt wurde oder dazukam, zählt mit
        with self._sperre:
            self._nur_bei_der_wahl()
            regale, je = self._regale(), self._vergeben()
            try:
                daten, umgestellt = plan.beschreibung(entwurf, regale, je, self._neue_kennung())
                plan.pruefe_belegt(daten, regale, je, self._belegung())
            except plan.EntwurfFehler as fehler:
                raise SitzungsFehler(str(fehler)) from None
            if umgestellt and not umstellen:
                raise plan.Umstellen(" ".join(umgestellt))
            self._ereignis(self._planeintrag(), "regal_beschrieben", daten)

    def entferne_regal(self, regal: str) -> None:
        """Nur, wenn in keinem seiner Kästen ein Buch oder ein wartender Scan steht."""
        if self._versand.bestand is None or not self._versand.kann_plan:
            raise SitzungsFehler("Dieser Server kennt keinen Regalplan.")
        self.verbinde()
        with self._sperre:
            self._nur_bei_der_wahl()
            r = next((r for r in self._regale() if r["regal"] == regal), None)
            if r is None:
                raise SitzungsFehler("Dieses Regal gibt es nicht mehr.")
            belegung = self._belegung()
            for k in r["kaesten"]:
                if satz := plan.kasten_belegt(k["kasten"], f"In Kasten {k['buchstabe']}", belegung):
                    raise SitzungsFehler(satz)
            # Der Name nur hier, für die Meldung, falls der Server ablehnt
            self._ereignis({**self._planeintrag(), "name": r["name"]}, "regal_entfernt", {"regal": regal})

    def blende_aus(self, kennung: str) -> None:
        """Ein abgelehnter Regalplan, der gelesen ist. Er bleibt liegen: Seine Kennungen sind vergeben."""
        with self._sperre:
            eintrag = next((e for e in self._versand.hiesig(self._schlange.abgelehnt())
                            if e["kennung"] == kennung and ist_plan(e) and not e.get("ausgeblendet")), None)
            if eintrag is None:
                raise SitzungsFehler("Diese Meldung gibt es nicht mehr.")
            self._schlange.lege({**eintrag, "ausgeblendet": True}, "abgelehnt")

    def _nur_bei_der_wahl(self) -> None:
        if self.phase != "wahl":
            raise SitzungsFehler("Während des Scannens ändert sich der Regalplan nicht.")

    def _planeintrag(self) -> dict:
        info = self._versand.info
        return {
            "kennung": self._neue_kennung(), "angelegt": self._jetzt(),
            "sammlung": info["sammlung"]["kennung"], "datenbestand": info["datenbestand"],
            "angaben": [], "ereignis": None, "fehler": None,
        }

    def _belegung(self) -> dict[tuple, list[int]]:
        """Je (Kasten, Boden): wie viele Bücher darin stehen und wie viele Scans dort warten."""
        offen = self._versand.offen()
        je_fach = abgleich.je_fach(self._versand.bestand, self._versand.gesendet() + offen)
        wartend = Counter((e["kasten"], e.get("boden")) for e in [
            *(e for e in offen if not e["ereignis"]),
            *(e for e in self._versand.hefte() if not e.get("ereignisse"))])
        return {ort: [je_fach[ort], wartend[ort]] for ort in {*je_fach, *wartend}}

    # Bücher

    def _buecher(self, kasten: abgleich.Kasten) -> dict[str, Boxbuch]:
        eintraege = self._versand.gesendet() + self._versand.offen()
        return abgleich.buecher(self._versand.bestand, eintraege, kasten)

    def _suchraum(self, kasten: abgleich.Kasten) -> list[abgleich.Kasten]:
        """Wo das Buch zu einem Scan gesucht wird: heute im Kasten. Die eine Stelle, um die Suche auf
        die ganze Wohnung zu erweitern."""
        return [kasten]

    def _gesucht(self, kasten: abgleich.Kasten) -> dict[str, Boxbuch]:
        return {k: b for ort in self._suchraum(kasten) for k, b in self._buecher(ort).items()}

    def _zweifel(self, kasten: abgleich.Kasten) -> list[dict]:
        return [e for e in self._versand.offen()
                if not e["ereignis"] and abgleich.im_eintrag(e, kasten)]

    def _liste(self, kasten: abgleich.Kasten) -> list[dict]:
        """Die Hefte ohne ISBN dieses Kastens."""
        return [e for e in self._versand.hefte()
                if abgleich.im_eintrag(e, kasten) and not e.get("ereignisse")]  # sonst schon zugeordnet

    def _kaesten(self) -> list[abgleich.Kasten]:
        wartendes = self._versand.offen() + self._versand.hefte() + [
            e for e in self._versand.gesendet() if abgleich.ist_neues_buch(e)]
        gefunden = abgleich.kaesten(self._versand.bestand, [e for e in wartendes if e.get("kasten")])
        regale = self._regale()
        if not regale:
            return gefunden
        # Mit Plan zählt nur die Kennung, und auch ein Kasten ohne jedes Buch steht zur Wahl
        codes = {k for k, _ in gefunden} | {k["kasten"] for r in regale for k in r["kaesten"]}
        return [(k, None) for k in sorted(codes, key=lambda k: regalfolge({"boden": k}, ""))]

    # Einträge

    def _hier(self) -> tuple[str, str | None, str | None]:
        """Kasten, Raum und Fach, in die gerade gescannt wird."""
        return (*self._kasten, self._fach)

    def _eintrag(self, isbn: str | None, grund: str | None = None, ort: tuple | None = None) -> dict:
        info = self._versand.info
        kasten, raum, boden = ort or self._hier()
        return {
            "kennung": self._neue_kennung(), "angelegt": self._jetzt(),
            "sammlung": info["sammlung"]["kennung"], "datenbestand": info["datenbestand"],
            "kasten": kasten, "raum": raum, "boden": boden, "isbn": isbn, "grund": grund,
            "angaben": [], "ereignis": None, "fehler": None,
        }

    def _jetzt(self) -> str:
        return self._uhr().astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")

    def _mit_ereignis(self, eintrag: dict, art: str, daten: dict) -> dict:
        """Der Eintrag, wie er zum Senden wartet. Passt er nicht zum Vertrag: SitzungsFehler."""
        ereignis = {
            "kennung": eintrag["kennung"], "geraet": self._schlange.geraet(), "zeitpunkt": self._jetzt(),
            "sammlung": eintrag["sammlung"], "art": art, "daten": daten,
        }
        try:
            vertrag.pruefe("ereignisse/ereignis", ereignis)
        except Exception:  # Die Meldung der Prüfung enthielte die Daten: sie geht nirgends hin
            raise SitzungsFehler("Passt nicht zum Vertrag und wird nicht gesendet.") from None
        return {**eintrag, "ereignis": ereignis, "grund": None}

    def _ereignis(self, eintrag: dict, art: str, daten: dict) -> None:
        self._schlange.lege(self._mit_ereignis(eintrag, art, daten))
        self.neues.set()

    # Ablauf

    def waehle(self, kasten: str, raum: str | None, boden: str | None = None) -> None:
        """Ab jetzt gehören alle Scans hierher. Steht der Kasten im Plan, braucht es eines seiner
        Fächer."""
        with self._sperre:
            if self._versand.bestand is None:
                raise SitzungsFehler("Diesen Kasten gibt es nicht.")
            regale = self._regale()
            if regale:
                raum = None
            if (kasten, raum) not in self._kaesten():
                raise SitzungsFehler("Diesen Kasten gibt es nicht.")
            geplant = next((k for r in regale for k in r["kaesten"] if k["kasten"] == kasten), None)
            if boden not in ([f["boden"] for f in geplant["faecher"]] if geplant else [None]):
                raise SitzungsFehler("Dieses Fach gibt es nicht." if boden else "Erst ein Fach wählen.")
            self._kasten, self._fach, self.phase = (kasten, raum), boden, "scannen"
            self._meldungen.clear()
            self._auswahl_jetzt = None
            merkname = f"ort:{self.sammlung['kennung']}"
        self._schlange.merke(merkname, [kasten, raum, boden])

    def fertig(self) -> None:
        with self._sperre:
            if self._kasten:
                self.phase, self._auswahl_jetzt = "abschluss", None
                self._hole_ausgaben_nach()

    def weiter(self) -> None:
        with self._sperre:
            if not self._kasten:
                return
            if self._fach is None and self._im_plan(self._kasten[0]):
                self.zur_wahl()  # Es ist kein Fach gewählt: nur die Fragen angesehen
            else:
                self.phase = "scannen"

    def _im_plan(self, kasten: str) -> bool:
        return any(k["kasten"] == kasten for r in self._regale() for k in r["kaesten"])

    def zeige_fragen(self, kasten: str, raum: str | None) -> None:
        """Vom Schluss aus zu den offenen Fragen eines anderen Kastens. Gescannt wird dabei nicht."""
        with self._sperre:
            ort = (kasten, raum)
            if self.phase != "abschluss" or ort not in self._kaesten() or not self._zweifel(ort):
                raise SitzungsFehler("Dort ist keine Frage offen.")
            self._kasten, self._fach, self._auswahl_jetzt = ort, None, None
            self._meldungen.clear()

    def zur_wahl(self) -> None:
        with self._sperre:
            self._kasten, self._fach, self.phase, self._auswahl_jetzt = None, None, "wahl", None

    def _melde(self, ton: str | None, kopf: str, isbn: str | None, buch: Boxbuch | None = None,
               eintrag: dict | None = None, heft: Kennzeichen | None = None) -> None:
        katalog = abgleich.laut_katalog(eintrag) if eintrag else ()
        self._meldungen.append({
            "nummer": next(self._nummern), "ton": ton, "kopf": kopf, "isbn": isbn,
            "heft": heft and anzeige.nummer(*heft),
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
            self._auswahl_jetzt = None
            self._ordne_ein(isbn, self._hier())
            self._doch_kein_heft(isbn)  # erst danach, damit bei einem Abbruch nichts verloren geht

    def liegt_noch(self, isbn: str) -> None:
        """Nach einem Neustart der Kamera: Das zuletzt gezählte Buch liegt noch da."""
        with self._sperre:
            if self.phase != "scannen":
                return
            self._auswahl_jetzt = None
            offen = any(z["isbn"] == isbn for z in self._zweifel(self._kasten))
            self._melde("schon", "Steht schon bei den offenen Fragen" if offen else "Schon gescannt", isbn)

    # Mehrere ISBN an einem Buch

    def auswahl(self, isbns: frozenset[str], buch: object = None,
                ersetzt: frozenset[str] = frozenset()) -> None:
        """Vor der Kamera liegt ein Buch mit mehreren ISBN: fragen, welche seine ist. Jedes Buch bekommt
        seine eigene Frage, auch mit denselben Nummern. `ersetzt`: die kleinere Frage zum selben Buch."""
        with self._sperre:
            if self.phase != "scannen":
                return
            eintrag = {**self._eintrag(None, "auswahl"), "isbns": sorted(isbns), "ausgaben": {}}
            self._schlange.lege(eintrag)
            vorige = self._offener_zweifel(self._auswahl_jetzt) if self._auswahl_jetzt else None
            if ersetzt and vorige and vorige.get("isbns") == sorted(ersetzt) \
                    and self._buch_der_frage.get(vorige["kennung"]) is buch:
                self._schlange.entferne(vorige["kennung"])  # erst danach: Nie steht keine Frage da
            self._auswahl_jetzt = eintrag["kennung"]
            self._buch_der_frage[eintrag["kennung"]] = buch
            self._melde("zweifel", "Mehrere ISBN – welche ist es?", None)
            if self._nachschlagen:
                self._hintergrund(lambda: self._ausgaben_nachgeschlagen(eintrag["kennung"]))

    def _hole_ausgaben_nach(self) -> None:
        """Titel, Verlag und Jahr, die bei einer Frage fehlen: Abbruch oder Katalog nicht erreichbar."""
        if not self._nachschlagen:
            return
        for z in self._versand.offen():
            if not z["ereignis"] and set(z.get("isbns", ())) - set(z.get("ausgaben", ())):
                self._hintergrund(lambda kennung=z["kennung"]: self._ausgaben_nachgeschlagen(kennung))

    def _ausgaben_nachgeschlagen(self, kennung: str) -> None:
        """Titel, Verlag und Jahr je ISBN, jede sofort, wenn sie da ist."""
        with self._sperre:
            eintrag = self._offener_zweifel(kennung)
        if eintrag is None:
            return
        for isbn in eintrag["isbns"]:
            if isbn in eintrag["ausgaben"]:
                continue
            try:
                angaben = self._nachschlagen(isbn)
            except Exception as fehler:  # dann bleibt es bei der Nummer
                print(f"Katalog: {type(fehler).__name__}", flush=True)
                continue
            if not angaben:
                continue
            a = angaben[0]
            ausgabe = {"titel": a.get("titel"), "verlag": a.get("verlag"), "jahr": a.get("erscheinungsjahr")}
            with self._sperre:
                if (stand := self._offener_zweifel(kennung)) is None:
                    return  # inzwischen gewählt oder verworfen
                self._schlange.lege({**stand, "ausgaben": {**stand["ausgaben"], isbn: ausgabe}})

    def waehle_isbn(self, kennung: str, isbn: str) -> object:
        """Ein Mensch sagt, welche ISBN das Buch hat; ab da geht sie den Weg jedes Scans. Zurück:
        das Buch laut Leser, zu dem die Frage gehörte."""
        with self._sperre:
            eintrag = self._offener_zweifel(kennung)
            if eintrag is None or not self._kasten or not abgleich.im_eintrag(eintrag, self._kasten) \
                    or isbn not in eintrag.get("isbns", ()):
                raise SitzungsFehler("Diese Frage gibt es nicht mehr.")
            # Das Fach des Buchs, auch wenn inzwischen ein anderes gewählt ist
            self._ordne_ein(isbn, (*self._kasten, eintrag.get("boden")))
            self._doch_kein_heft(isbn)
            self._schlange.entferne(kennung)  # erst danach, damit bei einem Abbruch nichts verloren geht
            return self._buch_der_frage.pop(kennung, None)

    def _ordne_ein(self, isbn: str, ort: tuple) -> None:
        if any(z["isbn"] == isbn for z in self._zweifel(self._kasten)):
            self._melde("schon", "Steht schon bei den offenen Fragen", isbn)
            return
        buecher = self._gesucht(self._kasten)
        z = zuordnen(isbn, [b.buch for b in buecher.values()])
        if z.art == Art.EINDEUTIG:
            self._scan(self._eintrag(isbn, ort=ort), isbn, z.exemplar, buecher[z.exemplar])
        elif z.art == Art.SCHON_GESCANNT:
            kopf = "Schon gescannt"
            if z.kandidaten:
                self._schlange.lege(self._eintrag(isbn, "zweites", ort))
                kopf = "Schon gescannt – noch eines? Frage am Schluss"
            self._melde("schon", kopf, isbn, buecher[z.exemplar])
        elif not z.kandidaten and not self._versand.bestand.fotografiert(*self._kasten) \
                and not self._anderswo(isbn):
            self._neu_gescannt(self._eintrag(isbn, ort=ort), isbn)
        else:
            eintrag = self._eintrag(isbn, "mehrere" if z.kandidaten else "keines", ort)
            self._schlange.lege(eintrag)
            if not z.kandidaten and self._lohnt_nachschlagen(isbn, buecher.values()):
                self._melde(None, "Schlage den Titel nach …", isbn)
                self._hintergrund(lambda: self._nachgeschlagen(eintrag["kennung"]))
            else:
                self._melde("zweifel", "Unklar – Frage am Schluss", isbn)

    def _buecher_anderswo(self):
        """Je Buch außerhalb des Suchraums sein Kasten und es selbst."""
        hier = self._suchraum(self._kasten)
        return ((ort, b) for ort in self._kaesten() if ort not in hier for b in self._buecher(ort).values())

    def _anderswo(self, isbn: str) -> bool:
        """Ob ein Buch außerhalb des Suchraums diese ISBN hat: Dann ist es vielleicht umgestellt."""
        return any(isbn in (b.buch.gescannt, b.buch.isbn, *b.buch.ausgaben)
                   for _, b in self._buecher_anderswo())

    def _steht_anderswo(self, isbn: str, regale: list[dict]) -> str | None:
        """Wo außerhalb des Suchraums ein Buch mit dieser ISBN steht, gescannt oder als Ausgabe
        eingetragen: eine mögliche Ausgabe genügt dafür nicht."""
        return next((anzeige.wo_steht(*ort, b.buch.standort.get("boden"), regale)
                     for ort, b in self._buecher_anderswo() if isbn in (b.buch.gescannt, b.buch.isbn)), None)

    def _neu_gescannt(self, eintrag: dict, isbn: str) -> None:
        """Ohne Fotos gibt es nichts zuzuordnen: Das Buch ist neu."""
        try:
            self._lege_neu(eintrag, isbn)
        except SitzungsFehler as fehler:
            self._melde("zweifel", str(fehler), isbn)
        else:
            buch = self._buecher(self._kasten).get(f"neu:{eintrag['kennung']}")
            self._melde("ok", "Neues Buch", isbn, buch)

    def _lege_neu(self, eintrag: dict, isbn: str, gewaehlt: bool = False) -> None:
        """Ein Scan mit `standort`: Das Exemplar dazu legt die Pipeline an. `gewaehlt`: Ein Mensch hat
        „Neues Buch“ gesagt, sie sucht dann auch anderswo keines, das nur umgestellt wäre."""
        standort = {"kasten": eintrag["kasten"]}
        if not self._regale() and (raum := eintrag["raum"] or self._kasten[1]):
            standort["raum"] = raum
        if boden := eintrag.get("boden"):
            standort["boden"] = boden
        eintrag["vorher"] = abgleich.erwartet(
            self._versand.bestand, self._versand.gesendet() + self._versand.offen(), isbn, standort)
        daten = {"isbn": isbn, "standort": standort, **({"eigenes_buch": True} if gewaehlt else {})}
        self._ereignis(eintrag, "isbn_gescannt", daten)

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
            buecher = self._gesucht((eintrag["kasten"], eintrag["raum"]))
            z = zuordnen(isbn, [b.buch for b in buecher.values()], angaben)
            eintrag["angaben"] = angaben
            # Ist inzwischen ein anderer Kasten dran, bleibt es still: Meldung und Ton gälten dem falschen
            hier = self._kasten is not None and abgleich.im_eintrag(eintrag, self._kasten)
            if z.art == Art.EINDEUTIG:
                self._scan(eintrag, isbn, z.exemplar, buecher[z.exemplar], laut=hier)
            else:
                self._schlange.lege({**eintrag, "grund": "mehrere" if z.kandidaten else "keines"})
                if hier:
                    self._melde("zweifel", "Unklar – Frage am Schluss", isbn, eintrag=eintrag)

    # Hefte ohne ISBN

    def heft(self, k: Kennzeichen) -> None:
        """Vor der Kamera liegt ein Heft mit ISSN oder Reclam-Nummer und ohne ISBN."""
        with self._sperre:
            if self.phase != "scannen":
                return
            self._neues_heft = self._auswahl_jetzt = None
            eintrag = next((e for e in self._liste(self._kasten) if (e["art"], e["nummer"]) == k), None)
            if eintrag:
                self._melde("schon", "Keine ISBN, weglegen – steht schon in der Liste", None, heft=k)
            else:
                eintrag = {**self._eintrag(None), "art": k.art, "nummer": k.nummer,
                           "name": None, "vorschlag": None}
                self._schlange.lege(eintrag, "hefte")
                self._neues_heft = (k, eintrag["kennung"])
                self._melde("ohne", "Keine ISBN, weglegen", None, heft=k)
            # Ohne Antwort beim letzten Mal wird noch einmal gefragt
            if k.art == "issn" and self._reihenname and not eintrag["name"] \
                    or k.art == "reclam" and self._nachschlagen and not eintrag["vorschlag"]:
                self._hintergrund(lambda: self._heft_nachgeschlagen(eintrag["kennung"]))

    def heft_mit_isbn(self, k: Kennzeichen) -> None:
        """Das liegende Heft hat doch eine ISBN: Sein neuer Eintrag verschwindet wieder."""
        with self._sperre:
            if self._neues_heft and self._neues_heft[0] == k:
                self._schlange.entferne(self._neues_heft[1], "hefte")
                self._neues_heft = None

    def _doch_kein_heft(self, isbn: str) -> None:
        """Erst die Seite mit der Reclam-Nummer gezeigt, dann die mit der ISBN: kein Heft ohne ISBN."""
        for e in self._liste(self._kasten):
            if e["art"] == "reclam" and reclam_isbn(e["nummer"]) == isbn:
                self._schlange.entferne(e["kennung"], "hefte")

    def _heft_eintrag(self, kennung: str) -> dict | None:
        return next((e for e in self._versand.hefte() if e["kennung"] == kennung), None)

    def _heft_nachgeschlagen(self, kennung: str) -> None:
        with self._sperre:
            eintrag = self._heft_eintrag(kennung)
        if eintrag is None:
            return
        try:
            if eintrag["art"] == "issn":
                ergebnis = {"name": self._reihenname(eintrag["nummer"])}
            else:
                ergebnis = {"vorschlag": self._reclam(eintrag["nummer"])}
        except Exception as fehler:  # dann bleibt es bei der Nummer
            print(f"Katalog: {type(fehler).__name__}", flush=True)
            return
        with self._sperre:
            if eintrag := self._heft_eintrag(kennung):  # nicht inzwischen abgehakt
                self._schlange.lege({**eintrag, **ergebnis}, "hefte")

    def _reclam(self, nummer: str) -> dict | None:
        """Nur, was der Katalog als Reclam-Heft mit dieser Nummer kennt."""
        for a in self._nachschlagen(reclam_isbn(nummer)):
            if a.get("titel") and ist_reclam_heft(a, nummer):
                return {"titel": a["titel"], "autoren": list(a.get("autoren") or ()),
                        "sprache": a.get("sprache"), "reihe": a["reihe"], "band": nummer}
        return None

    def _offenes_heft(self, kennung: str) -> dict:
        eintrag = self._heft_eintrag(kennung)
        if eintrag is None or eintrag.get("ereignisse") or not self._kasten \
                or not abgleich.im_eintrag(eintrag, self._kasten):
            raise SitzungsFehler("Diesen Eintrag gibt es nicht mehr.")
        return eintrag

    def hake_ab(self, kennung: str) -> None:
        with self._sperre:
            self._offenes_heft(kennung)
            self._schlange.entferne(kennung, "hefte")

    def ordne_zu(self, kennung: str, exemplar: str) -> None:
        """Ein Mensch sagt, welches Buch das Heft ist. Die ISBN dazu war nur gerechnet und bleibt hier."""
        with self._sperre:
            heft = self._offenes_heft(kennung)
            v = heft["vorschlag"]
            b = self._gesucht(self._kasten).get(exemplar)
            if not v or b is None or b.neu or not waehlbar_fuer_heft(b.buch):
                raise SitzungsFehler("Dieses Buch steht nicht zur Wahl.")
            # Was der Katalog nicht nennt, bleibt beim Buch, wie es ist
            heft["ereignisse"] = [
                self._mit_ereignis(self._eintrag(None), "angabe_korrigiert",
                                   {"exemplar": exemplar, "feld": feld, "wert": v[feld]})
                for feld in ("titel", "autoren", "reihe", "band") if v[feld]]
            # Erst alle beim Heft festhalten: Bricht es dazwischen ab, wird der Rest nachgeholt
            self._schlange.lege(heft, "hefte")
            self._uebertrage(heft)

    def _uebertrage(self, heft: dict) -> None:
        """Die Eingaben eines zugeordneten Hefts in die Warteschlange; noch einmal schadet nicht."""
        for eintrag in heft["ereignisse"]:
            self._schlange.lege(eintrag)
        self._schlange.entferne(heft["kennung"], "hefte")
        self._vorschlaege.clear()  # Titel und Autor des Buchs haben sich geändert
        self.neues.set()

    def _hole_nach(self) -> None:
        with self._sperre:
            for heft in self._schlange.hefte():
                if heft.get("ereignisse"):
                    try:
                        self._uebertrage(heft)
                    except (OSError, ValueError, KeyError, TypeError) as fehler:  # bleibt liegen, später wieder
                        print(f"Zuordnung: {type(fehler).__name__}", flush=True)

    def _heftkarte(self, eintrag: dict, buecher: dict[str, Boxbuch]) -> dict:
        stand = (eintrag["kennung"], eintrag["name"], bool(eintrag["vorschlag"]), tuple(
            (b.buch.exemplar, b.buch.gescannt, b.buch.bestaetigt) for b in buecher.values()))
        if (karte := self._heftkarten.get(stand)) is None:
            if len(self._heftkarten) > 200:
                self._heftkarten.clear()
            karte = self._heftkarten[stand] = anzeige.heft(eintrag, buecher)
        return karte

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
                raise SitzungsFehler("Diese Frage gibt es nicht mehr.")
            if wahl == "verwerfen":
                self._schlange.entferne(kennung)
                return
            if eintrag.get("isbns"):
                raise SitzungsFehler("Erst eine der ISBN wählen.")
            isbn, buecher = eintrag["isbn"], self._gesucht(self._kasten)
            if wahl == "neu":
                if not self._neu_moeglich(isbn, buecher):
                    raise SitzungsFehler("Ein Buch ohne Scan hat diese ISBN, der Server ordnet den Scan ihm zu.")
                self._lege_neu(eintrag, isbn, gewaehlt=True)
            elif wahl == "exemplar":
                b = buecher.get(exemplar)
                if b is None or b.neu or b.buch.gescannt is not None:
                    raise SitzungsFehler("Dieses Buch steht nicht zur Wahl.")
                self._ereignis(eintrag, "isbn_gescannt", {"isbn": isbn, "exemplar": exemplar})
            else:
                raise SitzungsFehler("Unbekannte Wahl.")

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

    def _regalsicht(self, regale: list[dict]) -> dict:
        """Der Plan mit den Büchern je Fach, die Kästen, die es schon gibt, und die bekannten Orte."""
        # In einem Durchgang gezählt: Die Seite fragt mehrmals je Sekunde, und der Plan hat viele Kästen
        je_fach = abgleich.je_fach(
            self._versand.bestand, self._versand.gesendet() + self._versand.offen())
        codes = dict.fromkeys([k["kasten"] for r in regale for k in r["kaesten"]]
                              + [kasten for kasten, _ in self._kaesten()])
        je = self._vergeben()
        offen = {
            "zweifel": Counter(e["kasten"] for e in self._versand.offen() if not e["ereignis"]),
            "hefte": Counter(e["kasten"] for e in self._versand.hefte() if not e.get("ereignisse")),
            "ohne_scan": abgleich.ohne_scan_je_kasten(
                self._versand.bestand, self._versand.gesendet() + self._versand.offen()),
        }
        belegung = self._belegung()
        return {
            "vergeben": {kasten: sorted(boeden) for kasten, boeden in je.items()},
            "regale": [anzeige.regal(r, je_fach, offen) for r in regale],
            "bekannte_kaesten": [anzeige.bekannter_kasten(
                code, regale, plan.bekannte_boeden(code, regale, je), belegung) for code in codes],
            "orte": anzeige.orte(regale, self._versand.bestand.orte()),
        }

    def _abgelehnt(self) -> list[dict]:
        liste = []
        for e in self._versand.hiesig(self._schlange.abgelehnt()):
            if e.get("ausgeblendet"):
                continue
            eintrag = {"isbn": e.get("isbn"), "meldung": e["fehler"], "art": e["ereignis"]["art"],
                       "kennung": e["kennung"]}
            if ist_plan(e):
                eintrag["name"] = e.get("name") or e["ereignis"]["daten"].get("name")
            liste.append(eintrag)
        return liste

    def gemerkt(self, name: str):
        return self._schlange.gemerkt(name)

    def merke(self, name: str, wert) -> None:
        self._schlange.merke(name, wert)

    def ansicht(self) -> dict:
        with self._sperre:
            rest = self._versand.rest()
            sammlung = self.sammlung
            gemerkt = sammlung and (self._schlange.gemerkt(f"ort:{sammlung['kennung']}")
                                    or self._schlange.gemerkt("kasten"))
            ergebnis = {
                "phase": self.phase, "sammlung": sammlung,
                "server_hinweis": self._versand.hinweis, "meldungen": list(self._meldungen),
                "kaesten": [], "kasten": None, "zaehler": None, "zweifel": [], "auswahl": None, "ohne_scan": [],
                "wartet_am_server": [], "hefte": [], "hefte_offen": 0, "andere_fragen": [],
                "plan_moeglich": self._versand.kann_plan, "regale": [], "bekannte_kaesten": [], "vergeben": {},
                "orte": {"wohnungen": [], "zimmer": []}, "ort": None,
                "gemerkter_kasten": gemerkt and gemerkt[:2],
                "gemerktes_fach": gemerkt[2] if gemerkt and len(gemerkt) > 2 else None,
                "abgelehnt": self._abgelehnt(),
                "wartend": rest["wartend"], "zweifel_offen": rest["zweifel"], "fremd": rest["fremd"],
            }
            if self._versand.bestand is None:
                return ergebnis
            regale = self._regale()
            if self._versand.kann_plan:
                ergebnis.update(self._regalsicht(regale))
            if self._kasten is None:
                im_plan = {k["kasten"] for r in regale for k in r["kaesten"]}
                ergebnis["kaesten"] = [
                    anzeige.kasten(k, self._buecher(k), len(self._zweifel(k)), len(self._liste(k)))
                    for k in self._kaesten() if k[0] not in im_plan]
                return ergebnis
            ergebnis["ort"] = anzeige.ort(self._kasten[0], self._fach, regale)
            buecher = self._buecher(self._kasten)
            ohne = [b for b in buecher.values() if b.buch.gescannt is None]
            zweifel = self._zweifel(self._kasten)
            ergebnis["kasten"] = {"kasten": self._kasten[0], "raum": self._kasten[1]}
            ergebnis["zaehler"] = {
                "gescannt": len(buecher) - len(ohne), "buecher": sum(not b.neu for b in buecher.values()),
                "neu": sum(b.neu for b in buecher.values()),
                "fach": sum(b.buch.gescannt is not None and b.buch.standort.get("boden") == self._fach
                            for b in buecher.values()) if self._fach else None,
                "zweifel": len(zweifel), "wartend": rest["wartend"]}
            schon = {b.buch.gescannt for b in buecher.values()} | {z["isbn"] for z in zweifel}
            gesucht = self._gesucht(self._kasten)
            frei = [b for b in gesucht.values() if b.buch.gescannt is None]
            ergebnis["zweifel"] = [self._frage(z, gesucht, frei, schon) for z in zweifel]
            ergebnis["auswahl"] = next(
                (z for z in ergebnis["zweifel"] if z["kennung"] == self._auswahl_jetzt), None)
            liste = self._liste(self._kasten)
            ergebnis["hefte_offen"] = len(liste)
            if self.phase == "abschluss":
                for z in ergebnis["zweifel"]:
                    if z.get("kandidaten") == [] and z["neu"]:  # sonst hieße es „Kein Buch passt“
                        z["anderswo"] = self._steht_anderswo(z["isbn"], regale)
                ergebnis["andere_fragen"] = [
                    anzeige.andere_fragen(*k, regale, n) for k in self._kaesten()
                    if k != self._kasten and (n := len(self._zweifel(k)))]
                ergebnis["ohne_scan"] = [anzeige.buch(b) for b in ohne]
                ergebnis["hefte"] = [self._heftkarte(e, gesucht) for e in liste]
                ergebnis["wartet_am_server"] = [
                    anzeige.wartend(e) for e in self._wartet_am_server()
                    if abgleich.im_eintrag(e, self._kasten)]
            return ergebnis

    def _frage(self, eintrag: dict, buecher: dict[str, Boxbuch], ohne: list[Boxbuch], schon: set) -> dict:
        if eintrag.get("isbns"):
            return anzeige.auswahl(eintrag, schon)
        stand = (eintrag["kennung"], bool(eintrag["angaben"]),
                 tuple((b.buch.exemplar, b.buch.gescannt, b.buch.isbn) for b in buecher.values()))
        if (z := self._vorschlaege.get(stand)) is None:
            if len(self._vorschlaege) > 200:
                self._vorschlaege.clear()
            z = self._vorschlaege[stand] = zuordnen(
                eintrag["isbn"], [b.buch for b in buecher.values()], eintrag["angaben"])
        return anzeige.frage(eintrag, z, buecher, ohne, self._neu_moeglich(eintrag["isbn"], buecher))
