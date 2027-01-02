"""Nach „Fertig“ liegt das letzte Buch oft noch da: Es darf nicht noch einmal zählen."""
from nachgestellt import ANDERE, ISBN, Fest, Strichcodes, Texterkennung, TEXT, exemplar, warte

import bilder
from test_auswahl import GRUENES, KARTON, ROTES, zeile
from kolophon_serienscan.aufdruck import Textleser
from kolophon_serienscan.buchwechsel import Buchwechsel
from kolophon_serienscan.leser import Leser

A, B, KEINER = frozenset({ISBN}), frozenset({ANDERE}), frozenset()


class Lauf:
    """Ein Kameralauf: ein neuer Leser, der vom vorigen nur das Buch kennt."""

    def __init__(self, konfig, vorher=None, ocr=lambda bild: []):
        lesen = konfig["lesen"]
        self.wechsel = vorher.wechsel if vorher else Buchwechsel(konfig)
        self.text = Textleser(ocr, lesen["gleiche_lesungen"], lesen["leere_lesungen"], lesen["versuche_je_bild"])
        self.leser = Leser(lesen, Strichcodes(), self.text, Fest(), wechsel=self.wechsel,
                           zuletzt=vorher and vorher.leser.zuletzt)
        self.n = vorher.n if vorher else 0
        self.gezaehlt, self.noch, self.gefragt = [], [], []

    def __call__(self, bild, code=KEINER, bilder_zahl=30):
        for _ in range(bilder_zahl):
            self.leser._strichcode.funde = [code]
            if isbn := self.leser.verarbeite(bild, self.n * 0.1):
                self.gezaehlt.append(isbn)
            if self.leser.noch:
                self.noch.append(self.leser.noch)
            if self.leser.auswahl:
                self.gefragt.append(self.leser.auswahl)
            self.text.abarbeiten()
            self.n += 1
        return self


def test_dasselbe_buch_zaehlt_nach_dem_neustart_nicht_noch_einmal(konfig):
    erster = Lauf(konfig)(ROTES, A)
    assert erster.gezaehlt == [ISBN]
    zweiter = Lauf(konfig, erster)(ROTES, A)
    assert (zweiter.gezaehlt, zweiter.noch) == ([], [ISBN])
    dritter = Lauf(konfig, zweiter)(ROTES, A)  # auch nach dem nächsten Neustart
    assert dritter.gezaehlt == []


def test_auch_gedruckt(konfig):
    ocr = lambda bild: [zeile(TEXT)]
    erster = Lauf(konfig, ocr=ocr)(ROTES)
    assert erster.gezaehlt == [ISBN]
    zweiter = Lauf(konfig, erster, ocr=ocr)(ROTES)
    assert (zweiter.gezaehlt, zweiter.noch) == ([], [ISBN])


def test_war_dazwischen_der_leere_karton_zu_sehen_zaehlt_es(konfig):
    zweiter = Lauf(konfig, Lauf(konfig)(ROTES, A))
    zweiter(KARTON, bilder_zahl=60)(ROTES, A)  # ein zweites Exemplar
    assert (zweiter.gezaehlt, zweiter.noch) == ([ISBN], [])


def test_war_es_schon_vor_dem_ende_weg_zaehlt_es_danach(konfig):
    erster = Lauf(konfig)(ROTES, A)
    erster(KARTON, bilder_zahl=60)
    zweiter = Lauf(konfig, erster)(ROTES, A)
    assert zweiter.gezaehlt == [ISBN]


def test_nach_einem_anderen_buch_zaehlt_es_wieder(konfig):
    zweiter = Lauf(konfig, Lauf(konfig)(ROTES, A))
    zweiter(GRUENES, B)(ROTES, A)
    assert zweiter.gezaehlt == [ANDERE, ISBN]


def test_mit_mehreren_isbn_wird_nicht_noch_einmal_gefragt(konfig):
    zweiter = Lauf(konfig, Lauf(konfig)(ROTES, A))(ROTES, A | B)
    assert (zweiter.gefragt, zweiter.noch) == ([], [ISBN])


def kamera_an(aufbau, seite, kasten):
    antwort = seite.post("/api/start", json={"kasten": kasten, "raum": None, "sammlung": "probe"})
    assert antwort.status_code == 200


def test_ein_anderer_kasten_bekommt_das_liegende_buch_nicht(aufbau):
    aufbau.fern.exemplare.append(exemplar(3, kasten="K02"))
    aufbau.sitzung.verbinde()
    seite = aufbau.seite()
    aufbau.kamera.zeige(bilder.mittig(bilder.strichcode(ISBN)))
    kamera_an(aufbau, seite, "K01")
    warte(lambda: aufbau.sitzung.ansicht()["meldungen"])
    seite.post("/api/fertig")
    aufbau.kamera.zu = False  # dieselbe Kunstkamera noch einmal öffnen
    kamera_an(aufbau, seite, "K02")
    meldung = warte(lambda: aufbau.sitzung.ansicht()["meldungen"])[-1]
    assert (meldung["kopf"], meldung["isbn"]) == ("Schon gescannt", ISBN)
    aufbau.betrieb.aus()
    aufbau.sitzung.sende()
    assert len(aufbau.fern.ereignisse) == 1 and aufbau.sitzung.ansicht()["zweifel"] == []


def test_nach_dem_wechsel_der_sammlung_ist_das_buch_neu(aufbau):
    aufbau.betrieb.an()
    aufbau.betrieb._leser.zuletzt = ISBN
    aufbau.betrieb.aus()
    aufbau.betrieb.vergiss_zuletzt()
    aufbau.betrieb.an()
    assert aufbau.betrieb._leser.zuletzt is None


def test_eine_wahl_auf_der_seite_zaehlt_als_zuletzt_gezaehlt(aufbau):
    aufbau.betrieb.an()
    buch = aufbau.betrieb._leser.buch
    aufbau.betrieb.aus()
    aufbau.betrieb.beantwortet(buch, ISBN)
    aufbau.betrieb.an()
    assert aufbau.betrieb._leser.zuletzt == ISBN
