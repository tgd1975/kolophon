"""Die Kamera beim Scannen: an, aus, was sie sich merkt und was bei Störungen geschieht."""
import cv2

import bilder
from nachgestellt import ISBN, TEXT, exemplar, warte
from kolophon_serienscan import betrieb


def test_eine_abgezogene_kamera_laesst_sich_neu_oeffnen(aufbau):
    oeffne = aufbau.betrieb._oeffne
    aufbau.betrieb.an()
    warte(aufbau.betrieb.jpeg)
    aufbau.kamera.zu = True
    warte(lambda: aufbau.betrieb.fehler)
    # `an` schließt zuerst die alte Quelle: Die nachgestellte ist erst beim Öffnen wieder da
    aufbau.betrieb._oeffne = lambda: setattr(aufbau.kamera, "zu", False) or oeffne()
    aufbau.betrieb.an()
    warte(aufbau.betrieb.jpeg)
    assert aufbau.betrieb.fehler is None and aufbau.betrieb.laeuft


def test_ein_fehler_beim_lesen_wird_gezeigt(aufbau):
    def kaputt(isbn):
        raise OSError("voll")

    aufbau.betrieb._gelesen = kaputt
    aufbau.betrieb.an()
    aufbau.kamera.zeige(bilder.mittig(bilder.strichcode(ISBN)))
    assert "OSError" in warte(lambda: aufbau.betrieb.fehler)


def test_zweimal_einschalten_oeffnet_einmal(aufbau):
    geoeffnet, oeffne = [], aufbau.betrieb._oeffne
    aufbau.betrieb._oeffne = lambda: geoeffnet.append(1) or oeffne()
    aufbau.betrieb.an()
    aufbau.betrieb.an()
    assert geoeffnet == [1]


def test_beim_ausschalten_bekommt_die_kamera_den_autofokus_zurueck(aufbau):
    aufbau.betrieb.an()
    assert aufbau.kamera.fokus == 60  # gemerkt
    aufbau.betrieb.aus()
    assert aufbau.kamera.werte[cv2.CAP_PROP_AUTOFOCUS] == 1


def test_die_schaerfe_wird_auf_der_platte_gemerkt(aufbau):
    aufbau.betrieb.an()
    aufbau.betrieb._leser.schaerfe._merke(77)
    assert aufbau.schlange.gemerkt("schaerfe") == 77


def test_nach_unscharfen_buechern_raet_der_hinweis_zum_scharfstellen(aufbau):
    zeilen = []
    aufbau.betrieb._miss = zeilen.append
    aufbau.betrieb.an()
    unscharf = {"schaerfe": 0.5, "ergebnis": "nichts", "gruende": ["unscharf"]}
    for _ in range(3):
        aufbau.betrieb._leser._messung._schreibe(unscharf)  # so kommt jedes Buch aus der Zeitmessung
    assert zeilen == [unscharf] * 3  # gemessen wird weiter wie bisher
    warte(lambda: "Neu scharfstellen" in aufbau.betrieb.hinweis)

    aufbau.betrieb.aus()
    aufbau.kamera.zu = False  # die nachgestellte lässt sich wieder öffnen
    aufbau.betrieb.an()  # gilt über das Aus- und Einschalten hinweg
    warte(lambda: "Neu scharfstellen" in aufbau.betrieb.hinweis)

    aufbau.betrieb.neu_scharfstellen()
    warte(lambda: "Einmal einstellen" in aufbau.betrieb.hinweis)
    assert aufbau.betrieb._unschaerfen.rat == ""


def test_scharfstellen_weiter_und_anderer_kasten_ueber_die_seite(aufbau):
    seite = aufbau.seite()
    seite.post("/api/start", json={"kasten": "K01", "raum": None, "sammlung": "probe"})
    seite.post("/api/schaerfe")
    assert aufbau.betrieb._leser.schaerfe.sucht

    seite.post("/api/fertig")
    assert seite.post("/api/weiter").status_code == 200
    assert aufbau.betrieb.laeuft and seite.get("/api/stand").json()["phase"] == "scannen"

    aufbau.fern.exemplare.append(exemplar(3, position=3))
    seite.post("/api/kaesten")
    stand = seite.get("/api/stand").json()
    assert not aufbau.betrieb.laeuft  # die Kamera ist frei
    assert stand["phase"] == "wahl" and stand["kaesten"][0]["buecher"] == 3


def test_der_aufdruck_kommt_ueber_den_eigenen_faden_an(aufbau):
    aufbau.betrieb._ocr = lambda bild: [([[10, 10], [200, 10], [200, 40], [10, 40]], TEXT)]
    aufbau.seite().post("/api/start", json={"kasten": "K01", "raum": None, "sammlung": "probe"})
    assert warte(lambda: aufbau.sitzung.ansicht()["meldungen"])[-1]["isbn"] == ISBN


def test_weiter_scannen_laedt_die_texterkennung_nicht_noch_einmal(aufbau, monkeypatch):
    """Nach einem Ausfall bliebe es sonst nicht beim zweiten Rechenweg, und jedes Mal dauerte das Laden."""
    geladen, gelesen = [], []
    monkeypatch.setattr(betrieb, "rapidocr", lambda konfig: geladen.append(konfig) or (
        lambda bild: gelesen.append(bild.shape) or []))
    aufbau.betrieb._ocr = None  # wie im Programm: erst beim ersten Bild
    for _ in range(2):
        gelesen.clear()
        aufbau.betrieb.an()
        warte(lambda: gelesen)
        aufbau.betrieb.aus()
    assert geladen == [aufbau.betrieb._konfig["lesen"]]  # samt `ocr_wege`


def test_ein_bild_das_niemand_lesen_kann_beendet_das_lesen_nicht(aufbau, capsys):
    """Scheitert auch der letzte Rechenweg, etwa weil der Speicher kurz voll ist, geht es mit dem nächsten
    Bild weiter. Sonst läse bis zu „Weiter scannen“ niemand mehr einen Aufdruck, und die Seite sagte nichts."""
    male = []

    def einmal_kaputt(bild):
        male.append(1)
        if len(male) == 1:
            raise MemoryError
        return [([[10, 10], [200, 10], [200, 40], [10, 40]], TEXT)]

    aufbau.betrieb._ocr = einmal_kaputt
    aufbau.seite().post("/api/start", json={"kasten": "K01", "raum": None, "sammlung": "probe"})
    assert warte(lambda: aufbau.sitzung.ansicht()["meldungen"])[-1]["isbn"] == ISBN
    assert "MemoryError" in capsys.readouterr().out
