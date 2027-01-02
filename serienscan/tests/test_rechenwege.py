"""Welcher Weg die Texterkennung rechnet: Reihenfolge und Rückfall, mit nachgestellten Wegen."""
import gc
import threading
import tomllib
import weakref

import numpy as np
import pytest

from conftest import WURZEL
from kolophon_serienscan import einstellungen
from kolophon_serienscan.cli import main
from kolophon_serienscan.rechenwege import Rueckfall, pruefe

BILD = np.zeros((4, 4), np.uint8)


class Weg:
    """Wird einmal gebaut und liest dann; `kaputt`: ab der wievielten Lesung er scheitert."""

    def __init__(self, name, kaputt=None, baut=True):
        self.name, self.kaputt, self.baut = name, kaputt, baut
        self.gebaut, self.gelesen = 0, []

    def baue(self):
        self.gebaut += 1
        if not self.baut:
            raise RuntimeError("kein Gerät")
        return self.lies

    def lies(self, bild):
        self.gelesen.append(bild)
        if self.kaputt is not None and len(self.gelesen) >= self.kaputt:
            raise RuntimeError("CL_OUT_OF_RESOURCES")
        return self.name


def kette(*wege):
    return Rueckfall([(weg.name, weg.baue) for weg in wege])


def meldungen(capsys):
    return capsys.readouterr().out.splitlines()


def test_der_erste_weg_liest_und_wird_einmal_genannt(capsys):
    erster, zweiter = Weg("Erster"), Weg("Zweiter")
    rechne = kette(erster, zweiter)
    assert [rechne(BILD), rechne(BILD)] == ["Erster", "Erster"]
    assert erster.gebaut == 1 and zweiter.gebaut == 0
    assert meldungen(capsys) == ["Texterkennung: Erster."]


def test_wer_sich_nicht_bauen_laesst_wird_uebersprungen(capsys):
    erster, zweiter = Weg("Erster", baut=False), Weg("Zweiter")
    rechne = kette(erster, zweiter)
    assert [rechne(BILD), rechne(BILD)] == ["Zweiter", "Zweiter"]
    assert erster.gebaut == 1
    assert meldungen(capsys) == [
        "Texterkennung: Erster ist ausgefallen (RuntimeError), weiter geht es mit Zweiter.",
        "Texterkennung: Zweiter."]


def test_faellt_er_mitten_im_scannen_aus_liest_der_naechste_dasselbe_bild(capsys):
    erster, zweiter = Weg("Erster", kaputt=2), Weg("Zweiter")
    rechne = kette(erster, zweiter)
    drei = [np.full((4, 4), n, np.uint8) for n in range(3)]
    assert [rechne(bild) for bild in drei] == ["Erster", "Zweiter", "Zweiter"]
    assert zweiter.gelesen[0] is drei[1]
    assert len(erster.gelesen) == 2  # kein Zurück
    assert meldungen(capsys) == [
        "Texterkennung: Erster.",
        "Texterkennung: Erster ist ausgefallen (RuntimeError), weiter geht es mit Zweiter."]


def test_der_ausgefallene_wird_nie_freigegeben():
    """Nach einem Hänger der Grafikeinheit beendet das Freigeben sonst das ganze Programm."""
    class Leser:
        def __call__(self, bild):
            raise RuntimeError("GPU hang")

    gebaut = []

    def baue():
        gebaut.append(weakref.ref(leser := Leser()))
        return leser

    rechne = Rueckfall([("Erster", baue), ("Zweiter", Weg("Zweiter").baue)])
    rechne(BILD)
    del rechne
    gc.collect()
    assert gebaut[0]() is not None


def test_scheitert_auch_der_letzte_kommt_die_ausnahme_durch(capsys):
    erster, letzter = Weg("Erster", kaputt=1), Weg("Letzter", kaputt=1)
    rechne = kette(erster, letzter)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            rechne(BILD)
    assert len(erster.gelesen) == 1 and letzter.gebaut == 1 and len(letzter.gelesen) == 2
    assert len(meldungen(capsys)) == 1


def test_laesst_sich_auch_der_letzte_nicht_bauen_wird_er_wieder_versucht():
    letzter = Weg("Letzter", baut=False)
    rechne = kette(letzter)
    for _ in range(2):
        with pytest.raises(RuntimeError):
            rechne(BILD)
    assert letzter.gebaut == 2


def test_nie_zwei_zugleich():
    """Nach „Weiter scannen“ kann der Faden davor noch rechnen, ein Netz verträgt nur eine Anfrage."""
    drin, weiter, zugleich = threading.Event(), threading.Event(), []

    def lies(bild):
        zugleich.append(drin.is_set())
        drin.set()
        weiter.wait(5)
        drin.clear()

    rechne = Rueckfall([("Weg", lambda: lies)])
    faeden = [threading.Thread(target=rechne, args=(BILD,)) for _ in range(2)]
    for faden in faeden:
        faden.start()
    drin.wait(5)
    weiter.set()
    for faden in faeden:
        faden.join(5)
    assert zugleich == [False, False]


def test_in_der_konfiguration_stehen_die_drei_wege_der_reihe_nach(konfig):
    assert konfig["lesen"]["ocr_wege"] == ["openvino-gpu", "openvino-cpu", "onnxruntime"]
    assert pruefe(konfig["lesen"]["ocr_wege"]) == konfig["lesen"]["ocr_wege"]


@pytest.mark.parametrize("wege", [["openvino-gpu", "cuda"], [], "onnxruntime"])
def test_eine_unbekannte_angabe_ist_ein_fehler(wege):
    with pytest.raises(ValueError, match="ocr_wege.*openvino-gpu, openvino-cpu, onnxruntime"):
        pruefe(wege)


def test_eine_unbekannte_angabe_haelt_schon_den_start_auf(monkeypatch, tmp_path, capsys):
    with (WURZEL / "config" / "serienscan.toml").open("rb") as datei:
        werte = tomllib.load(datei)
    werte["lesen"]["ocr_wege"] = ["cuda"]
    monkeypatch.setattr(einstellungen, "konfiguration", lambda *a: {**werte, "kataloge": {}})
    assert main(["--daten", str(tmp_path / "daten"), "--port", "0", "--kein-browser"]) == 1
    assert "ocr_wege" in capsys.readouterr().err
