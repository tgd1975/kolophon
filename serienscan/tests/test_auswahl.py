"""Mehrere ISBN an einem Buch: kurz fragen, ohne das Scannen anzuhalten (#67).

Alle Nummern, Titel und Namen sind erfunden.
"""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

import bilder
import nachgestellt
from bilder import ANDERE, ISBN
from nachgestellt import (DRITTE, LEER, TEXT, TEXT_ANDERE, Aufbau, Fest, Strichcodes, Texterkennung, Welt,
                          daten, kasten, kennung, warte)
from kolophon_serienscan import cli, einstellungen
from kolophon_serienscan.aufdruck import Textleser
from kolophon_serienscan.betrieb import weiterreichen
from kolophon_serienscan.buchwechsel import Buchwechsel
from kolophon_serienscan.messung import Messung
from kolophon_serienscan.strichcode import Fund
from kolophon_serienscan.leser import Leser
from kolophon_serienscan.sitzung import SitzungsFehler

A, B = frozenset({ISBN}), frozenset({ANDERE})
AB = A | B
ABC = AB | {DRITTE}
KEINE = frozenset()
TEXT_DRITTE = "ISBN 978-3-00-000002-7"
SEITE = Path(__file__).resolve().parents[1] / "src" / "kolophon_serienscan" / "seite"
EINS = {"titel": "Der Garten der Zahlen", "autoren": ["Vera Muster"], "verlag": "Musterverlag",
        "erscheinungsjahr": 1971, "sprache": "de"}


def buch(farbe, x=360, y=190):
    """Ein Buch im Karton: eine Fläche dieser Farbe (BGR) mit Streifen. `x`, `y`: wo es liegt."""
    teil = np.zeros((700, 1200, 3), np.uint8)
    teil[:] = farbe
    teil[::50] = tuple(c // 2 for c in farbe)
    return bilder.kamerabild((teil, x, y))


ROTES, GRUENES, BLAUES = buch((40, 40, 200)), buch((40, 180, 40)), buch((200, 80, 30))
GERUECKT = buch((40, 40, 200), 460, 230)  # das rote, zurechtgerückt
# Helle Seiten: dieselben Farben, an anderer Stelle, also eine andere Form
OBEN, UNTEN = buch((200, 210, 215), 60, 40), buch((200, 210, 215), 660, 340)
TEXT_VIERTE = "ISBN 978-3-00-000003-4"
VIERTE = "9783000000034"


def halb():
    """Der leere Karton, links im Schatten: seine Farben hat auch BLATT, nur anders verteilt."""
    return bilder.kamerabild((np.full((1080, 960, 3), 110, np.uint8), 960, 0), grund=70)


KARTON, BLATT = halb(), bilder.kamerabild((np.full((720, 1440, 3), 110, np.uint8), 240, 180), grund=70)


def zeile(text):
    return ([[10, 10], [200, 10], [200, 40], [10, 40]], text)


class Lauf:
    def __init__(self, konfig, ocr=None, strichcode=None, sitzung=None, messung=False):
        lesen = konfig["lesen"]
        self.text = Textleser(ocr or Texterkennung(), lesen["gleiche_lesungen"], lesen["leere_lesungen"],
                              lesen["versuche_je_bild"])
        self.leser = Leser(lesen, strichcode or Strichcodes(), self.text, Fest(),
                           Messung(konfig, lambda eintrag: None) if messung else None, wechsel=Buchwechsel(konfig))
        self.sitzung = sitzung
        self.n, self.gezaehlt, self.gefragt, self.wann = 0, [], [], []

    def __call__(self, folge):
        """Bilder im Abstand von 0,1 s."""
        for bild in folge:
            if isbn := self.leser.verarbeite(bild, self.n * 0.1):
                self.gezaehlt.append(isbn)
                self.wann.append(self.n)
            if self.leser.auswahl:
                self.gefragt.append(self.leser.auswahl)
            if self.sitzung:
                weiterreichen(self.leser, isbn, self.sitzung.lies, self.sitzung, self.sitzung)
            self.n += 1
            self.text.abarbeiten()  # statt des eigenen Fadens
        return self


class Tisch:
    """Was vor der Kamera liegt: ein Bild, die gedruckten Zeilen und die Strichcodes darauf."""

    def __init__(self, konfig, sitzung, messung=False):
        self.zeilen, self.codes, self.erst = (), KEINE, []  # `erst`: die ersten Lesungen, der Reihe nach
        self.lauf = Lauf(konfig, self._lies_text, self, sitzung, messung)

    def _lies_text(self, bild):
        return [zeile(z) for z in (self.erst.pop(0) if self.erst else self.zeilen)]

    def lies(self, grau, gruendlich=True):  # als Strichcodeleser
        return Fund(self.codes, None)

    def __call__(self, bild, *zeilen, codes=KEINE, n=30, erst=()):
        self.zeilen, self.codes, self.erst = zeilen, codes, list(erst)
        self.lauf([bild] * n)

    def waehle(self, isbn):
        """Auf der Seite, zur ersten offenen Frage."""
        sitzung = self.lauf.sitzung
        (z,) = fragen(sitzung)
        self.lauf.leser.beantwortet(sitzung.waehle_isbn(z["kennung"], isbn))


def fragen(sitzung):
    return [z for z in sitzung.ansicht()["zweifel"] if z["grund"] == "auswahl"]


def offen(welt):
    """Je offener Frage: die Nummern, und ob daneben „schon gescannt“ steht."""
    return [[(w["isbn"], w["gescannt"]) for w in z["wahl"]] for z in fragen(welt.sitzung)]


def gesendet(welt):
    return [d["isbn"] for _, d in daten(welt.sende())]


NEU_AB = [(ISBN, False), (ANDERE, False)]
A_GESCANNT = [(ISBN, True), (ANDERE, False)]


@pytest.fixture
def tisch(konfig, welt):
    return Tisch(konfig, welt.sitzung)


# Vor der Kamera


def test_zwei_strichcodes_fragen_nach_zwei_gleichen_bildern(konfig):
    assert Lauf(konfig, strichcode=Strichcodes(AB))([LEER] * 5).gefragt == []
    lauf = Lauf(konfig, strichcode=Strichcodes(AB, AB))([LEER] * 5)
    assert (lauf.gefragt, lauf.gezaehlt) == ([AB], [])


def test_eine_andere_menge_zaehlt_nicht_mit(konfig):
    lauf = Lauf(konfig, strichcode=Strichcodes(AB, ABC, AB, A | {DRITTE}))([LEER] * 5)
    assert lauf.gefragt == []


def test_zwei_gedruckte_fragen_einmal_solange_das_buch_liegt(konfig):
    lauf = Lauf(konfig, Texterkennung(*[[TEXT, TEXT_ANDERE]] * 300))([LEER] * 200)
    assert (lauf.gefragt, lauf.gezaehlt) == ([AB], [])
    assert lauf.leser.hinweis == "Zwei ISBN: eine wählen oder nächstes Buch"


def test_drei_gedruckte(konfig):
    lauf = Lauf(konfig, Texterkennung(*[[TEXT, TEXT_ANDERE, TEXT_DRITTE]] * 40))([LEER] * 30)
    assert lauf.gefragt == [ABC]
    assert lauf.leser.hinweis.startswith("Mehrere ISBN")


def test_zurechtgerueckt_gibt_keine_zweite_frage(tisch, welt):
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch(GERUECKT, TEXT, TEXT_ANDERE)
    tisch(ROTES)  # und die Texterkennung sieht am liegenden Buch gar nichts
    tisch(ROTES, TEXT, TEXT_ANDERE)
    assert (offen(welt), tisch.lauf.gefragt) == ([NEU_AB], [AB])


def test_weggenommen_und_wieder_hingelegt_wird_wieder_gefragt(tisch):
    """Ob es dasselbe Buch ist, weiß niemand: eine Frage zu viel."""
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch(LEER, n=60)
    tisch(ROTES, TEXT, TEXT_ANDERE)
    assert tisch.lauf.gefragt == [AB, AB]


# Eine Frage verschwindet nur durch Wahl oder „Verwerfen“


@pytest.mark.parametrize("je", [{"zeilen": (TEXT,)}, {"codes": A}], ids=["gedruckt", "strichcode"])
def test_das_naechste_buch_mit_nur_einer_davon_zaehlt_und_die_frage_bleibt(tisch, welt, je):
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch(GRUENES, *je.get("zeilen", ()), codes=je.get("codes", KEINE))
    assert (gesendet(welt), offen(welt)) == ([ISBN], [A_GESCANNT])


def test_ein_einzelner_strichcode_am_selben_buch_zaehlt_und_die_frage_bleibt(tisch, welt):
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch(ROTES, codes=A)
    assert (gesendet(welt), offen(welt)) == ([ISBN], [A_GESCANNT])


def test_ist_ein_strichcode_laenger_weg_zaehlt_der_andere_und_die_frage_bleibt(tisch, welt):
    tisch(ROTES, codes=AB, n=5)
    tisch(ROTES, codes=A, n=20)
    assert (gesendet(welt), offen(welt)) == ([ISBN], [A_GESCANNT])


# Direkter Buchwechsel, ohne leeren Karton


@pytest.mark.parametrize("zweites", [GRUENES, ROTES], ids=["anderes", "gleich_aussehend"])
@pytest.mark.parametrize("je", [{"zeilen": (TEXT,)}, {"codes": A}], ids=["gedruckt", "strichcode"])
def test_nach_einem_gezaehlten_wird_beim_naechsten_mit_beiden_gefragt(tisch, welt, je, zweites):
    """Auch am selben Buch, umgedreht oder weitergeblättert."""
    tisch(ROTES, *je.get("zeilen", ()), codes=je.get("codes", KEINE))
    tisch(zweites, TEXT, TEXT_ANDERE)
    assert (gesendet(welt), offen(welt)) == ([ISBN], [A_GESCANNT])


def test_zwei_baende_hintereinander_mit_denselben_nummern_geben_zwei_fragen(tisch, welt):
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch(GRUENES, TEXT, TEXT_ANDERE)
    assert offen(welt) == [NEU_AB, NEU_AB]


def test_zwei_baende_mit_zwei_strichcodes_geben_zwei_fragen(tisch, welt):
    tisch(ROTES, codes=AB)
    tisch(GRUENES, codes=AB)
    assert offen(welt) == [NEU_AB, NEU_AB]


def test_nach_der_wahl_zaehlt_das_naechste_buch_mit_einer_davon(tisch, welt):
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch.waehle(ISBN)
    tisch(GRUENES, TEXT_ANDERE)
    assert (gesendet(welt), offen(welt)) == ([ISBN, ANDERE], [])


def test_nach_dem_leeren_karton_zaehlt_auch_ein_gleich_aussehendes_buch(tisch, welt):
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch(LEER, n=60)
    tisch(ROTES, TEXT_DRITTE)
    assert [z["isbn"] for z in welt.zweifel] == [None, DRITTE]


# Hat das Buch mehrere gezeigt, zählt keine gedruckte von selbst


def test_wackelt_das_buch_und_eine_wird_uebersehen_zaehlt_keine(tisch, welt):
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch(GERUECKT, TEXT)
    assert (gesendet(welt), offen(welt)) == ([], [NEU_AB])


def test_schon_eine_lesung_mit_beiden_genuegt_fuer_die_frage(konfig, welt):
    ocr = Texterkennung([TEXT, TEXT_ANDERE], *[[TEXT]] * 300)
    Lauf(konfig, ocr, sitzung=welt.sitzung)([LEER] * 150)
    assert (gesendet(welt), offen(welt)) == ([], [NEU_AB])


def test_auch_nach_zwei_leeren_lesungen_am_selben_buch_zaehlt_keine(tisch, welt):
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch(GERUECKT)
    tisch(GERUECKT, TEXT, n=90)
    assert (gesendet(welt), offen(welt)) == ([], [NEU_AB])


# Gerückt und zweimal nichts gelesen: Das Buch ist nicht weg


def test_gerueckt_und_zweimal_nichts_gelesen_zaehlt_keine(tisch, welt):
    tisch(OBEN, TEXT, TEXT_ANDERE)
    tisch(UNTEN, n=60)
    tisch(UNTEN, TEXT, n=90)  # am unbewegten Bild liest sie erst nach Sekunden wieder
    assert (gesendet(welt), offen(welt)) == ([], [NEU_AB])


def test_nach_der_wahl_gerueckt_und_zweimal_nichts_gelesen_keine_zweite_frage(tisch, welt):
    tisch(OBEN, TEXT, TEXT_ANDERE)
    tisch.waehle(ISBN)
    tisch(UNTEN, n=60)
    tisch(UNTEN, TEXT, TEXT_ANDERE, n=90)
    assert (gesendet(welt), offen(welt), tisch.lauf.gefragt) == ([ISBN], [], [AB])


# Keine Nummer gemeinsam: ein anderes Buch, auch wenn es gleich aussieht


def zweifel(welt):
    return [z["isbn"] for z in welt.zweifel]


def test_ein_helles_blatt_mit_nur_einer_anderen_nummer_ist_das_naechste_buch(tisch, welt):
    tisch(OBEN, TEXT, TEXT_ANDERE)
    tisch(UNTEN, TEXT_DRITTE)
    assert (offen(welt), zweifel(welt)) == ([NEU_AB], [None, DRITTE])


def test_eine_einzelne_fehllesung_dazwischen_aendert_daran_nichts(tisch, welt):
    tisch(OBEN, TEXT, TEXT_ANDERE)
    tisch(UNTEN, TEXT_DRITTE, erst=[(TEXT_DRITTE,), (TEXT_VIERTE,)])
    assert (offen(welt), zweifel(welt)) == ([NEU_AB], [None, DRITTE])


def test_eine_einzelne_falsche_nummer_ist_noch_kein_anderes_buch(tisch, welt):
    tisch(OBEN, TEXT, TEXT_ANDERE)
    tisch(UNTEN, TEXT, erst=[(TEXT_DRITTE,)])
    assert (gesendet(welt), offen(welt), zweifel(welt)) == ([], [NEU_AB], [None])


def test_ohne_bewegung_gehoert_eine_neue_nummer_noch_zum_selben_buch(tisch, welt):
    tisch(OBEN, TEXT, TEXT_ANDERE)
    tisch(OBEN, TEXT_DRITTE)
    assert (gesendet(welt), offen(welt)) == ([], [[(ISBN, False), (ANDERE, False), (DRITTE, False)]])


@pytest.mark.parametrize("je", [
    {"zeilen": (TEXT_DRITTE, TEXT_VIERTE)}, {"codes": frozenset({DRITTE, VIERTE})},
], ids=["gedruckt", "strichcodes"])
def test_zwei_ganz_andere_nummern_geben_eine_eigene_frage(tisch, welt, je):
    tisch(OBEN, TEXT, TEXT_ANDERE)
    tisch(UNTEN, *je.get("zeilen", ()), codes=je.get("codes", KEINE))
    assert [[isbn for isbn, _ in z] for z in offen(welt)] == [[ISBN, ANDERE], [DRITTE, VIERTE]]


# Der leere Karton, wie die Zeitmessung ihn kennt


def test_der_leere_karton_wird_erkannt_auch_wenn_das_blatt_seine_farben_hat(konfig, welt):
    tisch = Tisch(konfig, welt.sitzung, messung=True)
    tisch(KARTON, n=40)  # daran lernt die Messung den leeren Karton
    tisch(BLATT, TEXT, TEXT_ANDERE)
    tisch(KARTON, n=60)
    tisch(BLATT, TEXT)
    assert (gesendet(welt), offen(welt)) == ([ISBN], [A_GESCANNT])


def test_ohne_gelerntes_leeres_bild_zaehlen_nur_die_farben(tisch, welt):
    tisch(BLATT, TEXT, TEXT_ANDERE)
    tisch(KARTON, n=60)
    tisch(BLATT, TEXT)
    assert (gesendet(welt), offen(welt)) == ([], [NEU_AB])


def test_sieht_schon_das_buch_wie_das_leere_bild_aus_zaehlen_nur_die_farben(konfig):
    """Dann ist das gelernte Bild falsch, und ein gerücktes Buch wäre sonst „weg“."""
    wechsel, winzig = Buchwechsel(konfig), np.full((36, 64, 3), 100.0)
    wechsel.nummer(1.0, 0.0, winzig)
    assert [wechsel.nichts(um, 2.0, winzig, lambda bild: True) for um in (3.0, 4.0, 5.0)] == [False] * 3


# Bücher mit einer ISBN zählen so schnell wie eh und je


def bis_gezaehlt(tisch, bild, *zeilen, **je):
    """Nach wie vielen Bildern des Abschnitts gezählt wurde."""
    ab, schon = tisch.lauf.n, len(tisch.lauf.wann)
    tisch(bild, *zeilen, **je)
    return [n - ab for n in tisch.lauf.wann[schon:]]


@pytest.mark.parametrize("bild,je", [
    (UNTEN, {"zeilen": (TEXT_DRITTE,)}), (GRUENES, {"zeilen": (TEXT_DRITTE,)}), (UNTEN, {"codes": {DRITTE}}),
], ids=["gleich_aussehend", "andere_farben", "umgedreht_strichcode"])
def test_das_naechste_buch_zaehlt_so_schnell_wie_ohne_vorgeschichte(konfig, welt, bild, je):
    zeilen, codes = je.get("zeilen", ()), frozenset(je.get("codes", ()))
    leer = Tisch(konfig, welt.sitzung)
    leer(LEER)  # gleich viele Bilder davor wie unten, sonst zählt schon die Rundung anders
    ohne = bis_gezaehlt(leer, bild, *zeilen, codes=codes)
    assert len(ohne) == 1
    for davor in ((TEXT, TEXT_ANDERE), (TEXT,)):  # nach einem mit zwei und nach einem gewöhnlichen
        tisch = Tisch(konfig, welt.sitzung)
        tisch(OBEN, *davor)
        assert bis_gezaehlt(tisch, bild, *zeilen, codes=codes) == ohne, davor
        assert bis_gezaehlt(tisch, OBEN if bild is UNTEN else ROTES, *zeilen, codes=codes) == []  # nur gerückt


# Nach der Wahl


def test_nach_der_wahl_zaehlt_am_liegenden_buch_keine_mehr_und_nichts_wird_gefragt(tisch, welt):
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch.waehle(ISBN)
    tisch(ROTES, TEXT, TEXT_ANDERE, n=5)
    assert tisch.lauf.leser.liegt and tisch.lauf.leser.hinweis.startswith("Gelesen")
    tisch(GERUECKT, TEXT_ANDERE)
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch(ROTES, codes=B)
    assert (gesendet(welt), offen(welt), tisch.lauf.gezaehlt) == ([ISBN], [], [])


def test_wieder_aufgelegt_darf_gefragt_werden_mit_schon_gescannt(tisch, welt):
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch.waehle(ISBN)
    tisch(LEER, n=60)
    tisch(ROTES, TEXT, TEXT_ANDERE)
    assert offen(welt) == [A_GESCANNT]


def test_laeuft_der_leser_neu_steht_schon_gescannt_dabei(konfig, tisch, welt):
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch.waehle(ISBN)
    Tisch(konfig, welt.sitzung)(ROTES, TEXT, TEXT_ANDERE)
    assert offen(welt) == [A_GESCANNT]


# Kommt eine Nummer dazu


def test_am_unbewegten_buch_ersetzt_die_groessere_frage_die_kleinere(tisch, welt):
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch(ROTES, TEXT, TEXT_ANDERE, TEXT_DRITTE)
    assert [len(z) for z in offen(welt)] == [3]


def test_nach_einer_bewegung_bleiben_beide_fragen(tisch, welt):
    """Es könnte das nächste Buch sein, das dem ersten gleicht."""
    tisch(ROTES, TEXT, TEXT_ANDERE)
    tisch(GERUECKT, TEXT, TEXT_ANDERE, TEXT_DRITTE)
    assert [len(z) for z in offen(welt)] == [2, 3]


def test_am_unveraenderten_bild_beantwortet_ein_aussetzer_nichts(konfig):
    """Sieht die Texterkennung nur noch eine, obwohl sich nichts geändert hat, wäre es geraten."""
    ocr = Texterkennung(*[[TEXT, TEXT_ANDERE]] * 4, *[[TEXT]] * 300)
    lauf = Lauf(konfig, ocr)([LEER] * 150)
    assert (lauf.gefragt, lauf.gezaehlt) == ([AB], [])
    assert "wählen" in lauf.leser.hinweis


def test_setzt_ein_strichcode_kurz_aus_bleibt_die_frage(konfig):
    lauf = Lauf(konfig, strichcode=Strichcodes(AB, AB, A, A, A, AB, A, A))([LEER] * 8)
    assert (lauf.gefragt, lauf.gezaehlt) == ([AB], [])


def test_ein_heft_mit_zwei_isbn_ist_kein_heft_ohne(konfig):
    lauf = Lauf(konfig, Texterkennung(*[[TEXT, TEXT_ANDERE, "ISSN1234-5679"]] * 60))
    hefte = []
    for _ in range(60):
        lauf([LEER])
        hefte += [lauf.leser.heft] if lauf.leser.heft else []
    assert (hefte, lauf.gefragt) == ([], [AB])


# In der Sitzung


def frage(welt):
    (z,) = welt.zweifel
    return z


def test_die_frage_steht_sofort_da_und_nichts_gilt_als_gescannt(welt):
    welt.sitzung.auswahl(AB)
    stand = welt.sitzung.ansicht()
    assert stand["auswahl"] == frage(welt)
    assert (frage(welt)["grund"], [w["isbn"] for w in frage(welt)["wahl"]]) == ("auswahl", [ISBN, ANDERE])
    assert (stand["zaehler"]["zweifel"], stand["zaehler"]["gescannt"], stand["zweifel_offen"]) == (1, 0, 1)
    assert stand["meldungen"][-1]["ton"] == "zweifel" and stand["meldungen"][-1]["isbn"] is None
    assert welt.sende() == []


def test_titel_verlag_und_jahr_kommen_nebenher(tmp_path):
    welt = Welt(tmp_path, kasten(), {ISBN: [EINS]}).start()
    welt.sitzung.auswahl(AB)
    assert welt.gefragt == [] and frage(welt)["wahl"][0]["titel"] is None  # die Nummern stehen schon da
    welt.nachschlagen_fertig()
    assert welt.gefragt == [ISBN, ANDERE]
    eins, zwei = frage(welt)["wahl"]
    assert (eins["titel"], eins["verlag"], eins["jahr"]) == ("Der Garten der Zahlen", "Musterverlag", 1971)
    assert (zwei["titel"], zwei["verlag"], zwei["jahr"]) == (None, None, None)
    assert welt.sende() == []


def test_faellt_der_katalog_aus_bleiben_die_nummern(tmp_path):
    welt = Welt(tmp_path, kasten())

    def katalog(isbn):
        raise RuntimeError("kaputt")

    welt.katalog_fragt = katalog
    welt.start().sitzung.auswahl(AB)
    welt.nachschlagen_fertig()
    assert [w["isbn"] for w in frage(welt)["wahl"]] == [ISBN, ANDERE]


def test_gewaehlt_waehrend_der_katalog_noch_antwortet_kommt_die_frage_nicht_wieder(welt):
    def katalog(isbn):
        if fragen(welt.sitzung):
            welt.sitzung.waehle_isbn(frage(welt)["kennung"], ISBN)
        return [EINS]

    welt.katalog_fragt = katalog
    welt.sitzung.auswahl(AB)
    welt.nachschlagen_fertig()
    assert fragen(welt.sitzung) == [] and gesendet(welt) == [ISBN]


def test_bei_jeder_nummer_steht_am_ende_ihr_titel(welt):
    welt.katalog.update({ISBN: [EINS], ANDERE: [{**EINS, "titel": "Das Meer der Namen"}]})
    welt.sitzung.auswahl(AB)
    welt.nachschlagen_fertig()
    assert [w["titel"] for w in frage(welt)["wahl"]] == ["Der Garten der Zahlen", "Das Meer der Namen"]


def test_die_wahl_geht_den_normalen_weg(welt):
    marke = object()  # das liegende Buch, zu dem die Frage gehört
    welt.sitzung.auswahl(AB, marke)
    assert welt.sitzung.waehle_isbn(frage(welt)["kennung"], ISBN) is marke
    assert welt.zweifel == [] and welt.sitzung.ansicht()["auswahl"] is None
    assert welt.sitzung.ansicht()["meldungen"][-1]["ton"] == "ok"
    assert daten(welt.sende()) == [("isbn_gescannt", {"isbn": ISBN, "exemplar": kennung(1)})]


def test_passt_die_gewaehlte_nicht_bleibt_ein_gewoehnlicher_zweifel(welt):
    welt.sitzung.auswahl(frozenset({DRITTE, "9783000000034"}))
    welt.sitzung.waehle_isbn(frage(welt)["kennung"], DRITTE)
    welt.nachschlagen_fertig()
    assert (frage(welt)["isbn"], frage(welt)["grund"]) == (DRITTE, "keines")
    assert welt.sende() == []


def test_gewaehlt_wird_auch_am_schluss(welt):
    welt.sitzung.auswahl(AB)
    welt.sitzung.fertig()
    assert welt.sitzung.ansicht()["auswahl"] is None
    welt.sitzung.waehle_isbn(frage(welt)["kennung"], ANDERE)
    assert daten(welt.sende()) == [("isbn_gescannt", {"isbn": ANDERE, "exemplar": kennung(2)})]


def test_verwerfen_aber_nicht_neu_oder_ein_buch_ohne_isbn_wahl(welt):
    welt.sitzung.auswahl(AB)
    for wahl, exemplar in (("neu", None), ("exemplar", kennung(1))):
        with pytest.raises(SitzungsFehler):
            welt.sitzung.klaere(frage(welt)["kennung"], wahl, exemplar)
    welt.sitzung.klaere(frage(welt)["kennung"], "verwerfen")
    assert welt.zweifel == [] and welt.sende() == []


@pytest.mark.parametrize("kennung_,isbn", [(None, DRITTE), ("falsch", ISBN)])
def test_was_nicht_zur_wahl_steht_wird_abgewiesen(welt, kennung_, isbn):
    welt.sitzung.auswahl(AB)
    with pytest.raises(SitzungsFehler):
        welt.sitzung.waehle_isbn(kennung_ or frage(welt)["kennung"], isbn)
    assert welt.sende() == []


def test_nicht_in_einem_anderen_kasten(welt):
    welt.sitzung.auswahl(AB)
    alt = frage(welt)["kennung"]
    welt.sitzung.waehle("K02", None)
    assert welt.sitzung.ansicht()["auswahl"] is None and welt.zweifel == []
    with pytest.raises(SitzungsFehler):
        welt.sitzung.waehle_isbn(alt, ISBN)


def test_das_naechste_buch_laesst_die_frage_offen(welt):
    welt.sitzung.auswahl(AB)
    welt.lies(DRITTE)
    assert welt.sitzung.ansicht()["auswahl"] is None
    assert [z["grund"] for z in welt.zweifel] == ["auswahl", "keines"]


def test_dieselben_nummern_am_naechsten_buch_sind_eine_eigene_frage(welt):
    welt.sitzung.auswahl(AB)
    welt.lies(DRITTE)
    welt.sitzung.auswahl(AB)
    assert [z["grund"] for z in welt.zweifel] == ["auswahl", "keines", "auswahl"]
    assert welt.sitzung.ansicht()["auswahl"] == welt.zweifel[2]


def test_ersetzt_wird_nur_was_der_leser_nennt(welt):
    welt.sitzung.auswahl(AB)
    welt.sitzung.auswahl(ABC, ersetzt=AB)
    assert [w["isbn"] for w in frage(welt)["wahl"]] == [ISBN, ANDERE, DRITTE]
    welt.sitzung.auswahl(AB)
    assert len(welt.zweifel) == 2


def test_eine_gezaehlte_nummer_steht_bei_der_frage_als_schon_gescannt(welt):
    welt.sitzung.auswahl(AB)
    welt.lies(ISBN)
    assert offen(welt) == [A_GESCANNT] and len(welt.sende()) == 1
    assert offen(welt) == [A_GESCANNT]  # auch wenn der Scan schon beim Server ist


def test_auch_eine_noch_ungeklaerte_zaehlt_als_schon_gescannt(welt):
    welt.sitzung.auswahl(frozenset({ISBN, DRITTE}))
    welt.lies(DRITTE)  # passt zu keinem Buch: selbst eine offene Frage
    assert offen(welt) == [[(ISBN, False), (DRITTE, True)]]


# Titel, Verlag und Jahr nachholen


def _ausfall(isbn):
    raise RuntimeError("nicht erreichbar")


def test_fehlende_titel_werden_beim_start_nachgeholt(tmp_path):
    welt = Welt(tmp_path, kasten())
    welt.katalog_fragt = _ausfall
    welt.start().sitzung.auswahl(AB)
    welt.nachschlagen_fertig()
    neu = Welt(tmp_path, welt.fern, {ISBN: [EINS]}).start()
    neu.nachschlagen_fertig()
    assert frage(neu)["wahl"][0]["titel"] == "Der Garten der Zahlen"
    assert neu.gefragt == [ISBN, ANDERE]
    neu.sitzung.verbinde()  # einmal je Start, nicht bei jeder Störung wieder
    assert neu.spaeter == []


def test_fehlende_titel_werden_bei_fertig_nachgeholt(tmp_path):
    welt = Welt(tmp_path, kasten(), {ISBN: [EINS]}).start()
    antwort, welt.katalog_fragt = welt.katalog_fragt, _ausfall
    welt.sitzung.auswahl(AB)
    welt.nachschlagen_fertig()
    assert frage(welt)["wahl"][0]["titel"] is None
    welt.katalog_fragt = antwort
    welt.sitzung.fertig()
    welt.nachschlagen_fertig()
    assert frage(welt)["wahl"][0]["titel"] == "Der Garten der Zahlen"


def test_nach_fertig_entsteht_keine_frage_mehr(welt):
    welt.sitzung.fertig()
    welt.sitzung.auswahl(AB)
    assert welt.zweifel == []


def test_die_frage_steht_beim_naechsten_start_wieder_da(welt):
    welt.sitzung.auswahl(AB)
    neu = Welt(welt.ordner, welt.fern).start()
    assert [w["isbn"] for w in frage(neu)["wahl"]] == [ISBN, ANDERE]
    assert neu.sende() == []
    neu.sitzung.waehle_isbn(frage(neu)["kennung"], ISBN)
    assert len(neu.sende()) == 1


def test_die_schlussmeldung_nennt_die_offene_auswahl(welt):
    welt.sitzung.auswahl(AB)
    welt.lies(DRITTE)
    text = " ".join(cli.schlussmeldung(welt.sitzung.rest()))
    assert "2 Fragen sind offen" in text and "1 Auswahl zwischen mehreren ISBN" in text
    zwei = " ".join(cli.schlussmeldung({"wartend": 0, "zweifel": 2, "fremd": 0, "auswahl": 2}))
    assert "2 Auswahlen zwischen mehreren ISBN" in zwei


def test_beim_beenden_mit_strg_c_steht_sie_da(welt, monkeypatch, capsys):
    welt.sitzung.auswahl(AB)

    def strg_c(self, sockets=None):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli.uvicorn.Server, "run", strg_c)
    monkeypatch.setattr(cli.Server, "info", lambda selbst: None)
    monkeypatch.setattr(cli.Sitzung, "verbinde", lambda selbst: False)
    monkeypatch.setattr(cli.signal, "signal", lambda *a: None)
    monkeypatch.setenv(einstellungen.SCHLUESSEL_VARIABLE, "nur-fuer-den-test")
    assert cli.main(["--daten", str(welt.ordner), "--port", "0", "--kein-browser"]) == 0
    assert "1 Auswahl zwischen mehreren ISBN" in capsys.readouterr().out


# Seite


def test_vom_aufdruck_bis_zur_wahl_ueber_die_seite(aufbau):
    seite = aufbau.seite()
    aufbau.betrieb._ocr = lambda bild: [zeile(TEXT), zeile(TEXT_ANDERE)]
    seite.post("/api/start", json={"kasten": "K01", "raum": None, "sammlung": "probe"})
    auswahl = warte(lambda: seite.get("/api/stand").json()["auswahl"])
    assert [w["isbn"] for w in auswahl["wahl"]] == [ISBN, ANDERE]
    wahl = {"kennung": auswahl["kennung"], "isbn": ISBN}
    assert seite.post("/api/isbn", json=wahl).status_code == 200
    stand = seite.get("/api/stand").json()
    assert (stand["auswahl"], stand["zweifel"], stand["zaehler"]["gescannt"]) == (None, [], 1)
    warte(lambda: seite.get("/api/stand").json()["kamera"]["hinweis"].startswith("Gelesen"))
    antwort = seite.post("/api/isbn", json=wahl)
    assert (antwort.status_code, antwort.json()["meldung"]) == (409, "Diese Frage gibt es nicht mehr.")


def test_im_betrieb_zaehlt_nach_der_wahl_das_naechste_buch(aufbau):
    seite, zeilen = aufbau.seite(), [TEXT, TEXT_ANDERE]
    aufbau.betrieb._ocr = lambda bild: [zeile(z) for z in zeilen]
    aufbau.kamera.zeige(ROTES)
    seite.post("/api/start", json={"kasten": "K01", "raum": None, "sammlung": "probe"})
    auswahl = warte(lambda: seite.get("/api/stand").json()["auswahl"])
    seite.post("/api/isbn", json={"kennung": auswahl["kennung"], "isbn": ISBN})
    zeilen[:] = [TEXT_ANDERE]
    aufbau.kamera.zeige(GRUENES)
    # Die zweite passt hier zu keinem Buch: eine offene Frage, also ist sie gezählt
    warte(lambda: [z["isbn"] for z in seite.get("/api/stand").json()["zweifel"]] == [ANDERE])


def test_vom_strichcode_zur_frage_und_fertig_zeigt_sie(aufbau):
    seite = aufbau.seite()
    seite.post("/api/start", json={"kasten": "K01", "raum": None, "sammlung": "probe"})
    aufbau.kamera.zeige(bilder.kamerabild((bilder.strichcode(ISBN), 100, 100), (bilder.strichcode(ANDERE), 1000, 600)))
    warte(lambda: seite.get("/api/stand").json()["auswahl"])
    assert seite.get("/api/stand").json()["zaehler"]["zweifel"] == 1
    seite.post("/api/fertig")
    stand = seite.get("/api/stand").json()
    assert stand["phase"] == "abschluss" and [z["grund"] for z in stand["zweifel"]] == ["auswahl"]
    assert not aufbau.fern.ereignisse
    seite.post("/api/weiter")
    assert seite.get("/api/stand").json()["zaehler"]["zweifel"] == 1


def test_die_wahl_braucht_keks_und_herkunft(aufbau):
    koerper = {"kennung": "x", "isbn": ISBN}
    assert aufbau.seite(angemeldet=False).post("/api/isbn", json=koerper).status_code == 403
    seite = aufbau.seite()
    assert seite.post("/api/isbn", json=koerper, headers={"Origin": "https://boese.invalid"}).status_code == 403
    del seite.headers["Origin"]
    assert seite.post("/api/isbn", json=koerper).status_code == 403


def test_am_schluss_stehen_die_fragen_vor_allem_anderen():
    html = (SEITE / "index.html").read_text(encoding="utf-8")
    ab = html.index('id="abschluss"')
    orte = [html.index(f'id="{name}"', ab) for name in ("zweifel", "hefte-teil", "ohne", "wartet-teil")]
    assert orte == sorted(orte)


def test_die_offenen_fragen_sind_ein_knopf_zu_den_fragen():
    """Eine Anzeige, keine zweite daneben; antippen beendet das Scannen wie „Fertig“."""
    html = (SEITE / "index.html").read_text(encoding="utf-8")
    assert html.count('id="zweifel-zahl"') == 1 and '<button id="zweifel-zahl"' in html
    skript = (SEITE / "seite.js").read_text(encoding="utf-8")
    assert '["zweifel-zahl", "/api/fertig"]' in skript and "offene Frage" in skript
    assert "w.gescannt" in skript and "schon gescannt" in skript
    assert '"keydown"' in skript and "/api/isbn" in skript
    assert "zuhalten" not in skript + html


# Ein Stück aus seite.js ausführen, ohne Browser
_SCHNITT = """
const s = require("fs").readFileSync(process.argv[1], "utf8");
const stueck = (ab, bis) => {
  const a = s.indexOf(ab), b = s.indexOf(bis, a);
  if (a < 0 || b < 0) throw new Error("nicht gefunden: " + ab);
  return s.slice(a, b + bis.length);
};
"""


def im_skript(programm):
    lauf = subprocess.run(["node", "-e", _SCHNITT + programm, str(SEITE / "seite.js")],
                          capture_output=True, text=True, check=True)
    return json.loads(lauf.stdout)


@pytest.mark.skipif(not shutil.which("node"), reason="node fehlt")
def test_die_zifferntasten_waehlen_nicht_im_auswahlfeld_und_nicht_doppelt():
    gewaehlt = im_skript("""
const code = stueck("const TASTE_PAUSE_MS", ";") + " let tasteBis = 0; "
  + stueck('document.addEventListener("keydown"', "\\n});");
let hoere, jetzt = 10000, gewaehlt = [];
new Function("document", "Date", "waehleIsbn", "tasten", code)(
  { addEventListener: (_, x) => { hoere = x; } }, { now: () => jetzt },
  (z, w) => gewaehlt.push(w), { wahl: ["erste", "zweite"] });
const taste = (key, feld, mehr) => hoere({ key, preventDefault() {}, ...mehr,
  target: { closest: (was) => feld && was.split(", ").includes(feld) ? {} : null } });
const schritte = [];
const merke = () => { schritte.push(gewaehlt.splice(0)); jetzt += 10000; };
taste("2"); merke();
taste("2", "select"); taste("2", "input"); merke();
taste("3"); taste("a"); taste("2", null, { repeat: true }); taste("2", null, { ctrlKey: true }); merke();
taste("1"); jetzt += 100; taste("2"); merke();
console.log(JSON.stringify(schritte));
""")
    assert gewaehlt == [["zweite"], [], [], ["erste"]]


@pytest.mark.skipif(not shutil.which("node"), reason="node fehlt")
def test_der_knopf_zu_den_offenen_fragen_verschwindet_bei_null():
    staende = im_skript("""
const code = stueck('$("zweifel-zahl").hidden', "jetzt klären`;");
console.log(JSON.stringify([0, 1, 2].map((n) => {
  const knopf = {};
  new Function("$", "z", code)(() => knopf, { zweifel: n });
  return [knopf.hidden, knopf.textContent];
})));
""")
    assert [verborgen for verborgen, _ in staende] == [True, False, False]
    assert [text for _, text in staende[1:]] == ["1 offene Frage – jetzt klären", "2 offene Fragen – jetzt klären"]
    # Ohne das bliebe der Knopf trotz `hidden` stehen: Er hat eine eigene Anzeigeart
    assert "[hidden] { display: none !important; }" in (SEITE / "seite.css").read_text(encoding="utf-8")
