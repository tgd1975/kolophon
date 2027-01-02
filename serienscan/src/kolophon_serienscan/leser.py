"""Bild für Bild: Strichcode, sonst der Aufdruck; gemeldet wird jedes Buch einmal, auch ein Heft
ohne ISBN und eines, bei dem zwischen mehreren ISBN zu wählen ist.

Kein Bild wird gespeichert. Gehalten werden nur die gemittelten Bilder für die Texterkennung.
"""
import time

import cv2
import numpy as np

from .aufdruck import Textleser
from .auswahl import Auswahlzaehler
from .buchwechsel import Buchwechsel
from .hefte import Heftzaehler
from .messung import Blick, Messung
from .strichcode import Strichcodeleser, breite
from .zaehler import Zaehler


class Leser:
    rat = staticmethod(lambda: "")  # von außen: was hilft, wenn sonst nichts zu sagen ist

    def __init__(self, konfig, strichcode: Strichcodeleser, text: Textleser, schaerfe,
                 messung: Messung | None = None, *, wechsel: Buchwechsel, zuletzt: str | None = None):
        """`zuletzt`: die ISBN, die ein Leser davor zuletzt gezählt hat und deren Buch noch daliegen
        kann. Mit `wechsel` von damals zeigt sich, ob inzwischen etwas anderes zu sehen ist."""
        self.zuletzt = zuletzt  # gilt, solange danach nichts anderes zu sehen war
        self._vorher = zuletzt  # noch aus dem Lauf davor: Sie zählt nicht noch einmal
        self.noch: str | None = None  # in diesem Bild: Das schon gezählte Buch liegt noch da
        self._wechsel = wechsel
        self._konfig, self._strichcode, self.text, self.schaerfe = konfig, strichcode, text, schaerfe
        self._zaehler = Zaehler(konfig["gleiche_lesungen"], konfig["weg_sekunden"])
        self._messung = messung
        self._hefte = Heftzaehler(konfig["ohne_isbn_lesungen"], konfig["ohne_isbn_sekunden"],
                                  konfig["leere_lesungen"], konfig["weg_sekunden"])
        self._auswahl = Auswahlzaehler(konfig["gleiche_lesungen"], konfig["weg_sekunden"])
        self.auswahl = None  # die in diesem Bild gestellte Frage: zwischen diesen ISBN
        self.ersetzt: frozenset[str] = frozenset()  # und die Frage zum selben Buch, die sie ablöst
        self.heft = None  # das in diesem Bild gemeldete Heft ohne ISBN
        self.ueberholt = None  # das Heft, das in diesem Bild doch eine ISBN zeigt
        self._befund = 0
        self.hinweis = ""
        self._nummer = 0
        self._code_zuletzt = float("-inf")
        self._bewegt = 0.0
        self._gegeben = float("-inf")
        self._erledigt = False  # dieses ruhige Bild hat schon ein Buch gezählt
        self._winzig = self._ruhig = self._gruen = None
        self._hell = 0.0
        self._kasten_bilder = 0

    @property
    def liegt(self) -> bool:
        """Das Buch vor der Kamera ist schon gezählt."""
        return (self._zaehler.liegt is not None or self._auswahl.gewaehlt
                or self._hefte.liegt(self._bewegt))

    @property
    def buch(self) -> object:
        """Sagt, zu welchem liegenden Buch eine Frage gehört."""
        return self._auswahl.buch

    def beantwortet(self, buch: object) -> None:
        """Auf der Seite wurde gewählt; kommt aus deren Faden."""
        self._auswahl.beantwortet(buch)

    def verarbeite(self, bild: np.ndarray, jetzt: float) -> str | None:
        """`bild`: BGR. Zurück: die ISBN eines neu gehaltenen Buchs, sonst None. Dazu `heft`,
        `ueberholt`, `auswahl` und `ersetzt`."""
        beginn = time.perf_counter()
        self.heft = self.ueberholt = self.auswahl = self.noch = None
        self._nummer += 1
        # Rot wie bei Handscannern: Schwarz auf Rot wird so zu Schwarz auf Weiß. Dazwischen auch grau.
        mitteln = self._nummer % self._konfig["grau_jedes"] != 0
        grau = bild[:, :, 2].copy() if mitteln else cv2.cvtColor(bild, cv2.COLOR_BGR2GRAY)
        fund = self._strichcode.lies(grau, self._nummer % self._konfig["gruendlich_jedes"] == 0)
        self._beobachte(bild, grau, jetzt, mitteln)
        # Strichcodes gelten am ruhigen Bild: In Bewegung wäre die Hand mit im Vergleich
        if fund.isbns and jetzt > self._bewegt and self._wechsel.nummer(jetzt, self._bewegt, self._winzig):
            self._auswahl.anderes_buch()
        befund = self.text.befund  # vom anderen Faden, als Ganzes
        if befund.nummer != self._befund:
            self._befund = befund.nummer
            self._pruefe_wechsel(befund)
            if self._hefte.lesung(befund, jetzt):
                self.text.leerlauf = 0
        if fund.isbns:
            self._hefte.isbn(jetzt)
        elif not self.schaerfe.sucht:
            self._hefte.strichcode(fund.issns, jetzt)

        if self.schaerfe.sucht:  # danach ist es ein neues Bild, auch wenn sich nichts bewegt hat
            self.text.neues_bild()
        if self.schaerfe.sucht or self._bewegt == jetzt:
            self._erledigt = False
        isbn = None
        zwei = len(fund.isbns) > 1
        sicht = fund.isbns if zwei else frozenset()  # mehrere Nummern, die gerade zu sehen sind
        menge = self._auswahl.codes(fund.isbns, jetzt, self._bewegt)  # dieselben, oft genug gleich gelesen
        if fund.isbns:
            self._code_zuletzt = jetzt
            self.text.vergiss()
            if not zwei:
                isbn = next(iter(fund.isbns))
        elif jetzt - self._code_zuletzt > self._konfig["weg_sekunden"] and not self.schaerfe.sucht:
            # Text lesen kostet viel Rechenzeit: erst, wenn das Buch kurz still und ohne Strichcode
            # da ist, und nach einigen Versuchen am selben Bild nur noch ab und zu. Nie ganz aufhören:
            # Wird das Bild langsam heller oder rückt das Buch ein wenig, gilt das nicht als Bewegung.
            # Ein gezähltes Buch, das liegen bleibt, zählte dabei aber noch einmal
            if jetzt - self._bewegt <= self._konfig["still_sekunden"]:
                self.text.neues_bild()
            elif mitteln and (self.text.leerlauf < self._konfig["versuche_je_bild"]
                              or not self._erledigt
                              and jetzt - self._gegeben >= self._konfig["erneut_sekunden"]):
                self.text.gib(self._ruhig.astype(np.uint8), self._gruen.astype(np.uint8),
                              (jetzt, self._bewegt, self._winzig))
                self._gegeben = jetzt
            isbn = self.text.isbn
            zwei = self.text.zwei
            sicht, menge = self.text.menge, self.text.mehrere

        # Rot und grau sind verschieden scharf: Scharfgestellt wird an immer gleich gemachten Bildern
        gleich = cv2.cvtColor(bild, cv2.COLOR_BGR2GRAY) if mitteln and self.schaerfe.sucht else grau
        self.schaerfe.schritt(gleich, isbn or menge or self._hefte.kandidat(jetzt), jetzt)
        if zwei:
            self._zaehler.verwirf()
        zaehlbar = isbn if isbn and self._auswahl.darf(isbn, bool(fund.isbns), jetzt) else None
        neu = not self.schaerfe.sucht and self._zaehler.nimm(zaehlbar, jetzt)
        if not self.schaerfe.sucht:
            frage, self.ersetzt = self._auswahl.faellig(jetzt, self._bewegt)
            self.auswahl = frage or None
        self._erledigt = self._erledigt or neu
        if neu or self.auswahl:
            self.ueberholt = self._hefte.zurueck(self._bewegt)
            self._hefte.isbn(jetzt)
        elif not (isbn or zwei or self.schaerfe.sucht):
            # Anders als ein gezähltes Buch wird ein Heft weiter gelesen: Seine ISBN kann noch kommen
            self.heft = self._hefte.nimm(jetzt, self._bewegt, self._zaehler.liegt is not None)
            if self.heft:
                self._auswahl.anderes_buch()
        neu = self._merke_zuletzt(isbn if neu else None)
        self._kasten_bilder = self._kasten_bilder + 1 if fund.kasten is not None else 0
        lange = self._kasten_bilder > self._konfig["hinweis_bilder"]
        self.hinweis = self._sage(sicht, isbn, fund.kasten if lange else None)
        if self._messung:
            self._miss(fund, grau, isbn if neu else None, jetzt, time.perf_counter() - beginn)
        return isbn if neu else None

    def _merke_zuletzt(self, gezaehlt: str | None) -> bool:
        """Zurück: ob wirklich ein Buch zu zählen ist."""
        vorher = self._vorher
        if vorher and (gezaehlt == vorher or self.auswahl and vorher in self.auswahl):
            self.noch, self.auswahl, self._vorher = vorher, None, None
            return False
        if gezaehlt:
            self.zuletzt, self._vorher = gezaehlt, None
        elif self.auswahl or self.heft:
            self._nichts_mehr_davon()
        return bool(gezaehlt)

    def _nichts_mehr_davon(self) -> None:
        """Etwas anderes ist zu sehen: Dieselbe ISBN ist danach ein neues Buch."""
        self.zuletzt = self._vorher = None

    def _pruefe_wechsel(self, befund) -> None:
        """Eine neue Lesung: ob sie ein anderes Buch zeigt, und welche Nummern dazu gehören."""
        if not befund.merkmal:  # das leere Bild zum Anwärmen
            return
        um, bewegt, winzig = befund.merkmal
        if self._wechsel.veraltet(um):
            return
        if befund.isbn:
            anderes = self._wechsel.nummer(um, bewegt, winzig)
        else:
            anderes = self._wechsel.nichts(um, bewegt, winzig, self._zeigt_leer)
            if anderes:
                self._nichts_mehr_davon()
        if anderes:
            self._auswahl.anderes_buch()
        self._auswahl.gedruckt(befund.nummern, um, bewegt)

    def _zeigt_leer(self, winzig: np.ndarray) -> bool:
        """Den leeren Karton kennt die Zeitmessung; ohne sie zählen nur die Farben."""
        return self._messung is not None and self._messung.zeigt_leer(winzig)

    def _miss(self, fund, grau: np.ndarray, gezaehlt: str | None, jetzt: float, rechenzeit: float) -> None:
        """Ein Fehler hier beendet nur das Messen, nie das Scannen."""
        try:
            lesungen = []
            while self.text.lesungen:
                lesungen.append(self.text.lesungen.popleft())
            code = next(iter(fund.isbns)) if len(fund.isbns) == 1 else None
            self._messung.bild(
                Blick(self._winzig, grau, self._bewegt == jetzt, self.liegt, self.schaerfe.sucht,
                      breite(fund.kasten), code, rechenzeit, len(fund.isbns) > 1), lesungen, jetzt)
            if gezaehlt:
                self._messung.erkannt(gezaehlt, "strichcode" if code else "aufdruck", jetzt)
            elif self.auswahl:
                self._messung.auswahl(self.auswahl, jetzt)
            elif self.heft:
                self._messung.heft(self.heft, jetzt)
        except Exception as fehler:
            self._ohne_messung(fehler)

    def ende(self) -> None:
        """Das Buch, das beim Abschalten noch daliegt, zählt auch."""
        if self._messung:
            try:
                self._messung.ende()
            except Exception as fehler:
                self._ohne_messung(fehler)

    def _ohne_messung(self, fehler: Exception) -> None:
        self._messung = None
        print(f"Die Zeitmessung ist ausgefallen ({type(fehler).__name__}), gescannt wird weiter.", flush=True)

    def _beobachte(self, bild: np.ndarray, grau: np.ndarray, jetzt: float, mitteln: bool) -> None:
        """Helligkeit, Bewegung und die gemittelten Bilder."""
        h, b = grau.shape
        hell = float(bild[h // 4:h - h // 4:8, b // 4:b - b // 4:8].mean())
        self._hell = 0.9 * self._hell + 0.1 * hell if self._nummer > 1 else hell
        winzig = cv2.resize(bild, (64, 36), interpolation=cv2.INTER_AREA).astype(float)
        if self._winzig is None or abs(winzig - self._winzig).mean() > self._konfig["ruhig"]:
            self._bewegt = jetzt
        self._winzig = winzig
        # Über mehrere Bilder gemittelt rauscht es weniger
        if mitteln or self._ruhig is None:
            neu = self._bewegt == jetzt or self._ruhig is None or self.schaerfe.sucht
            self._ruhig = grau.astype(np.float32) if neu else 0.7 * self._ruhig + 0.3 * grau
            gruen = cv2.extractChannel(bild, 1)
            if neu:
                self._gruen = gruen.astype(np.float32)
            else:
                cv2.accumulateWeighted(gruen, self._gruen, 0.3)

    def _sage(self, sicht: frozenset[str], isbn: str | None, kasten) -> str:
        if self.schaerfe.sucht:
            return "Einmal einstellen: Buch vor die Kamera, still halten"
        gezaehlt = isbn and not sicht and isbn == self._zaehler.liegt
        if not gezaehlt and (hinweis := self._auswahl.hinweis(sicht, isbn)):
            return hinweis
        if self._zaehler.liegt is not None:
            return "Gelesen – nächstes Buch"
        if self._hefte.liegt(self._bewegt):
            return "Keine ISBN, weglegen"
        if self.schaerfe.vorlaeufig or self._hefte.sieht_strichcode:
            return "Lese, weiter still halten"
        if kasten is not None:
            kurz, lang = self._konfig["code_breite"]
            if breite(kasten) < kurz:
                return "Näher heran"
            return "Etwas weiter weg" if breite(kasten) > lang else "Still halten oder etwas verschieben"
        if self._hell < self._konfig["dunkel"]:
            return "Zu dunkel, Licht aufs Buch"
        return self.rat() or "Strichcode oder ISBN ins Kernfenster"
