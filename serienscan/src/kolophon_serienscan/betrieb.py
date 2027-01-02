"""Die Kamera läuft nur beim Scannen: ein Faden liest, ein zweiter die gedruckte Nummer.

Kein Bild wird gespeichert. Für die Anzeige wird das jüngste verkleinert weitergereicht.
"""
import threading
import time
from collections.abc import Callable, Iterator

import cv2
import numpy as np

from .aufdruck import Textleser, rapidocr
from .buchwechsel import Buchwechsel
from .kamera import KeineKamera, Neuestes
from .leistung import Leistung
from .leser import Leser
from .messung import Messung
from .schaerfe import Schaerfe, Unschaerfen
from .strichcode import Strichcodeleser
from .warteschlange import Warteschlange

_NEU_OEFFNEN = "„Fertig“ antippen, dann „Weiter scannen“."


def weiterreichen(leser: Leser, isbn: str | None, gelesen: Callable[[str], None], hefte=None,
                  fragen=None, noch: Callable[[str], None] | None = None) -> None:
    """Was der Leser zu einem Bild meldet, der Reihe nach an die Sitzung."""
    if hefte:
        if leser.ueberholt:  # vor der ISBN: Deren Meldung steht dann zuletzt da
            hefte.heft_mit_isbn(leser.ueberholt)
        if leser.heft:
            hefte.heft(leser.heft)
    if isbn:
        gelesen(isbn)
    if noch and leser.noch:
        noch(leser.noch)
    if fragen and leser.auswahl:
        fragen.auswahl(leser.auswahl, leser.buch, leser.ersetzt)


class Kamerabetrieb:
    def __init__(self, konfig, oeffne: Callable, merkzettel: Warteschlange,
                 gelesen: Callable[[str], None], ocr: Callable | None = None, hefte=None,
                 miss: Callable[[dict], None] | None = None, leistung: Leistung | None = None,
                 fragen=None, noch: Callable[[str], None] | None = None):
        """`oeffne()` liefert eine Quelle wie `cv2.VideoCapture`; `gelesen` bekommt jedes Buch,
        `hefte` die ohne ISBN (`heft`, `heft_mit_isbn`), `fragen` die mit mehreren (`auswahl`),
        `miss` zu jedem Buch die Zeitmessung. `leistung` gilt, solange die Kamera läuft. `noch`
        erfährt nach einem Neustart, dass das zuletzt gezählte Buch noch daliegt."""
        self._konfig, self._oeffne, self._merkzettel, self._gelesen = konfig, oeffne, merkzettel, gelesen
        # Was über das Aus- und Einschalten hinweg gilt
        self._noch, self._wechsel = noch, Buchwechsel(konfig)
        self._zuletzt: str | None = None
        self._liegendes: object = None
        self._ocr, self._hefte, self._fragen, self._miss = ocr, hefte, fragen, miss
        self._leistung = leistung or Leistung("")
        self._sperre = threading.RLock()
        self._strom: Neuestes | None = None
        self._faden: threading.Thread | None = None
        self._leser: Leser | None = None
        self._halt = threading.Event()
        self.fehler: str | None = None
        self._unschaerfen = Unschaerfen(konfig)  # gilt über das Aus- und Einschalten hinweg

    @property
    def laeuft(self) -> bool:
        return self._strom is not None

    @property
    def hinweis(self) -> str:
        return self._leser.hinweis if self._leser else ""

    @property
    def liegt(self) -> bool:
        return bool(self._leser and self._leser.liegt)

    def _texterkennung(self, bild):
        """Erst beim ersten Aufdruck geladen, dann behalten."""
        if self._ocr is None:
            self._ocr = rapidocr(self._konfig["lesen"])
        return self._ocr(bild)

    def an(self) -> None:
        with self._sperre:
            if self._strom and not self._strom.aus:
                return
            self.aus()
            try:
                quelle = self._oeffne()
            except KeineKamera as fehler:
                self.fehler = str(fehler)
                return
            self.fehler = None
            self._halt = threading.Event()
            rahmen, kamera = self._konfig["fenster"]["rahmen"], self._konfig["kamera"]
            schaerfe = Schaerfe(
                quelle, self._konfig["schaerfe"],
                (rahmen[0] / kamera["breite"], rahmen[1] / kamera["hoehe"]),
                self._merkzettel.gemerkt("schaerfe"),
                lambda wert: self._merkzettel.merke("schaerfe", wert))
            lesen = self._konfig["lesen"]
            text = Textleser(self._texterkennung, lesen["gleiche_lesungen"], lesen["leere_lesungen"],
                             lesen["versuche_je_bild"])
            text.starte()
            # Die Modelle jetzt laden, nicht erst beim ersten Buch ohne Strichcode
            text.gib(np.zeros((64, 64), np.uint8))
            self._leser = Leser(self._konfig["lesen"], Strichcodeleser(), text, schaerfe,
                                Messung(self._konfig, self._gemessen) if self._miss else None,
                                wechsel=self._wechsel, zuletzt=self._zuletzt)
            self._leser.rat = lambda: self._unschaerfen.rat
            self._strom = Neuestes(quelle)
            self._faden = threading.Thread(
                target=self._lies, args=(self._strom, self._leser, self._halt), daemon=True)
            self._faden.start()
            self._leistung.an()

    def _gemessen(self, zeile: dict) -> None:
        """Jedes Buch der Zeitmessung: geschrieben wird es, und die Schärfe wird mitverfolgt."""
        self._miss(zeile)
        self._unschaerfen.buch(zeile)

    def aus(self) -> None:
        with self._sperre:
            if not self._strom:
                return
            self._halt.set()
            self._leistung.aus()
            self._faden.join(10)
            self._leser.ende()
            self._leser.text.ende()
            self._leser.schaerfe.zurueck()
            self._zuletzt, self._liegendes = self._leser.zuletzt, self._leser.buch
            self._strom.ende()
            self._strom = self._faden = self._leser = None

    def _lies(self, strom: Neuestes, leser: Leser, halt: threading.Event) -> None:
        letzte = 0
        while not halt.is_set():
            if strom.nummer == letzte:
                if strom.aus:
                    self.fehler = f"Die Kamera liefert kein Bild mehr. {_NEU_OEFFNEN}"
                    return
                time.sleep(0.005)
                continue
            letzte = strom.nummer
            try:
                isbn = leser.verarbeite(strom.bild, time.monotonic())
                weiterreichen(leser, isbn, self._gelesen, self._hefte, self._fragen, self._noch)
            except Exception as fehler:  # ein Fehler darf das Lesen nicht still beenden
                self.fehler = f"Fehler beim Lesen ({type(fehler).__name__}). {_NEU_OEFFNEN}"
                print(self.fehler, flush=True)
                return

    def beantwortet(self, buch: object, isbn: str) -> None:
        """Auf der Seite wurde gewählt: Liegt das Buch noch da, ist es damit erledigt."""
        with self._sperre:
            if self._leser:
                self._leser.beantwortet(buch)
                if buch is not None and buch is self._leser.buch:
                    self._leser.zuletzt = isbn
            elif buch is not None and buch is self._liegendes:
                self._zuletzt = isbn

    def vergiss_zuletzt(self) -> None:
        """Nach dem Wechsel der Sammlung ist jedes Buch neu."""
        with self._sperre:
            self._zuletzt = self._liegendes = None

    def neu_scharfstellen(self) -> None:
        with self._sperre:
            if self._leser:
                self._leser.schaerfe.neu()
                self._unschaerfen.vergiss()

    def jpeg(self) -> bytes | None:
        strom = self._strom
        if strom is None or (bild := strom.bild) is None:
            return None
        anzeige = self._konfig["anzeige"]
        klein = cv2.resize(bild, (anzeige["breite"], anzeige["hoehe"]), interpolation=cv2.INTER_AREA)
        gut, daten = cv2.imencode(".jpg", klein, [cv2.IMWRITE_JPEG_QUALITY, anzeige["jpeg_guete"]])
        return daten.tobytes() if gut else None

    def strom(self) -> Iterator[bytes]:
        """Das Kamerabild als MJPEG, solange die Kamera läuft."""
        pause = 1 / self._konfig["anzeige"]["bilder_je_sekunde"]
        while self.laeuft and (daten := self._naechstes()) is not None:
            yield b"--bild\r\nContent-Type: image/jpeg\r\n\r\n" + daten + b"\r\n"
            time.sleep(pause)

    def _naechstes(self) -> bytes | None:
        while self.laeuft and not self._strom.aus:
            if daten := self.jpeg():
                return daten
            time.sleep(0.01)
        return None
