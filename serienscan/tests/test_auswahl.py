"""Mehrere ISBN an einem Buch: kurz fragen, ohne das Scannen anzuhalten (#67).

Alle Nummern, Titel und Namen sind erfunden.
"""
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


def grau(hell):
    return bilder.kamerabild(grund=hell)


def nach_bild(**je):
    """Texterkennung, deren Antwort von der Helligkeit des Bilds abhängt: `g90=["…"]`."""
    return lambda bild: Texterkennung(je.get(f"g{round(float(bild.mean()), -1):.0f}", []))(bild)


class Lauf:
    def __init__(self, konfig, ocr=None, strichcode=None):
        lesen = konfig["lesen"]
        self.text = Textleser(ocr or Texterkennung(), lesen["gleiche_lesungen"], lesen["leere_lesungen"],
                              lesen["versuche_je_bild"])
        self.leser = Leser(lesen, strichcode or Strichcodes(), self.text, Fest())
        self.n, self.gezaehlt, self.gefragt, self.geklaert = 0, [], [], []

    def __call__(self, folge):
        """Bilder im Abstand von 0,1 s."""
        for bild in folge:
            if isbn := self.leser.verarbeite(bild, self.n * 0.1):
                self.gezaehlt.append(isbn)
            if self.leser.auswahl:
                self.gefragt.append(self.leser.auswahl)
            if self.leser.geklaert:
                self.geklaert.append(self.leser.geklaert)
            self.n += 1
            self.text.abarbeiten()  # statt des eigenen Fadens
        return self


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


def test_angestossen_fragt_es_nicht_noch_einmal(konfig):
    ocr = nach_bild(g90=[TEXT, TEXT_ANDERE], g100=[TEXT, TEXT_ANDERE])
    assert Lauf(konfig, ocr)([grau(90)] * 30 + [grau(100)] * 60).gefragt == [AB]


def test_weggenommen_und_wieder_hingelegt_wird_wieder_gefragt(konfig):
    """Ob die Frage schon da steht, entscheidet die Sitzung."""
    lauf = Lauf(konfig, nach_bild(g90=[TEXT, TEXT_ANDERE]))
    lauf([grau(90)] * 30 + [grau(150)] * 60 + [grau(90)] * 30)
    assert lauf.gefragt == [AB, AB]


def test_das_naechste_buch_zaehlt_die_frage_bleibt(konfig):
    ocr = nach_bild(g90=[TEXT, TEXT_ANDERE], g150=[TEXT_DRITTE])
    lauf = Lauf(konfig, ocr)([grau(90)] * 30 + [grau(150)] * 40)
    assert (lauf.gefragt, lauf.gezaehlt, lauf.geklaert) == ([AB], [DRITTE], [])


def test_die_andere_zugehalten_beantwortet_die_frage(konfig):
    ocr = nach_bild(g90=[TEXT, TEXT_ANDERE], g150=[TEXT])
    lauf = Lauf(konfig, ocr)([grau(90)] * 30 + [grau(150)] * 40)
    assert (lauf.gefragt, lauf.gezaehlt, lauf.geklaert) == ([AB], [ISBN], [AB])


def test_danach_zaehlt_die_zweite_nummer_desselben_buchs_nicht_mehr(konfig):
    ocr = nach_bild(g90=[TEXT, TEXT_ANDERE], g150=[TEXT], g120=[TEXT_ANDERE])
    lauf = Lauf(konfig, ocr)([grau(90)] * 30 + [grau(150)] * 40 + [grau(120)] * 40)
    assert (lauf.gezaehlt, lauf.geklaert) == ([ISBN], [AB])


def test_am_unveraenderten_bild_beantwortet_ein_aussetzer_nichts(konfig):
    """Sieht die Texterkennung nur noch eine, obwohl sich nichts geändert hat, wäre es geraten."""
    ocr = Texterkennung(*[[TEXT, TEXT_ANDERE]] * 4, *[[TEXT]] * 300)
    lauf = Lauf(konfig, ocr)([LEER] * 150)
    assert (lauf.gefragt, lauf.gezaehlt) == ([AB], [])
    assert "wählen" in lauf.leser.hinweis


def test_der_strichcode_beantwortet_die_frage_auch_ohne_bewegung(konfig):
    funde = Strichcodes(*[KEINE] * 30, *[A] * 20)
    lauf = Lauf(konfig, Texterkennung(*[[TEXT, TEXT_ANDERE]] * 100), funde)([LEER] * 50)
    assert (lauf.gefragt, lauf.gezaehlt, lauf.geklaert) == ([AB], [ISBN], [AB])


def test_setzt_ein_strichcode_kurz_aus_bleibt_die_frage(konfig):
    lauf = Lauf(konfig, strichcode=Strichcodes(AB, AB, A, A, A, AB, A, A))([LEER] * 8)
    assert (lauf.gefragt, lauf.gezaehlt) == ([AB], [])


def test_ist_ein_strichcode_laenger_weg_gilt_der_andere(konfig):
    lauf = Lauf(konfig, strichcode=Strichcodes(*[AB] * 5, *[A] * 20))([LEER] * 25)
    assert (lauf.gezaehlt, lauf.geklaert) == ([ISBN], [AB])


def test_was_schon_gezaehlt_ist_wird_nicht_mehr_gefragt(konfig):
    ocr = Texterkennung(*[[TEXT]] * 2, *[[TEXT, TEXT_ANDERE]] * 100)
    lauf = Lauf(konfig, ocr)([LEER] * 100)
    assert (lauf.gezaehlt, lauf.gefragt) == ([ISBN], [])
    assert lauf.leser.hinweis.startswith("Gelesen")


def test_nach_der_wahl_zaehlt_am_liegenden_buch_keine_mehr(konfig):
    ocr = nach_bild(g90=[TEXT, TEXT_ANDERE], g150=[TEXT_ANDERE])
    lauf = Lauf(konfig, ocr)([grau(90)] * 30)
    lauf.leser.beantwortet(AB)
    lauf([grau(90)] * 5)
    assert lauf.leser.liegt and lauf.leser.hinweis.startswith("Gelesen")
    lauf([grau(150)] * 40)
    assert lauf.gezaehlt == [] and lauf.geklaert == []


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


def test_die_wahl_geht_den_normalen_weg(welt):
    welt.sitzung.auswahl(AB)
    assert welt.sitzung.waehle_isbn(frage(welt)["kennung"], ISBN) == AB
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


def test_dieselbe_auswahl_entsteht_nicht_zweimal(welt):
    welt.sitzung.auswahl(AB)
    welt.lies(DRITTE)
    welt.sitzung.auswahl(AB)
    stand = welt.sitzung.ansicht()
    assert [z["grund"] for z in welt.zweifel] == ["auswahl", "keines"]
    assert stand["meldungen"][-1]["ton"] == "schon" and stand["auswahl"]["grund"] == "auswahl"


def test_kommt_am_selben_buch_eine_nummer_dazu_gibt_es_eine_frage(welt):
    welt.sitzung.auswahl(AB)
    welt.sitzung.auswahl(ABC)
    assert [w["isbn"] for w in frage(welt)["wahl"]] == [ISBN, ANDERE, DRITTE]


def test_beantwortet_die_kamera_die_frage_verschwindet_sie(welt):
    welt.sitzung.auswahl(AB)
    welt.lies(ISBN)
    welt.sitzung.geklaert(AB)
    assert welt.zweifel == [] and len(welt.sende()) == 1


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
    assert "2 Zweifel sind offen" in text and "1 Auswahl zwischen mehreren ISBN" in text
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
    zeile = lambda t: ([[10, 10], [200, 10], [200, 40], [10, 40]], t)
    aufbau.betrieb._ocr = lambda bild: [zeile(TEXT), zeile(TEXT_ANDERE)]
    seite.post("/api/start", json={"kasten": "K01", "raum": None})
    auswahl = warte(lambda: seite.get("/api/stand").json()["auswahl"])
    assert [w["isbn"] for w in auswahl["wahl"]] == [ISBN, ANDERE]
    wahl = {"kennung": auswahl["kennung"], "isbn": ISBN}
    assert seite.post("/api/isbn", json=wahl).status_code == 200
    stand = seite.get("/api/stand").json()
    assert (stand["auswahl"], stand["zweifel"], stand["zaehler"]["gescannt"]) == (None, [], 1)
    warte(lambda: seite.get("/api/stand").json()["kamera"]["hinweis"].startswith("Gelesen"))
    antwort = seite.post("/api/isbn", json=wahl)
    assert (antwort.status_code, antwort.json()["meldung"]) == (409, "Diese Frage gibt es nicht mehr.")


def test_vom_strichcode_zur_frage_und_fertig_zeigt_sie(aufbau):
    seite = aufbau.seite()
    seite.post("/api/start", json={"kasten": "K01", "raum": None})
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
    assert '"keydown"' in skript and "/api/isbn" in skript
    assert "zuhalten" not in skript + html
