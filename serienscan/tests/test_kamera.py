"""Welche Kamera, wie sie geöffnet wird, und immer nur das jüngste Bild. Ohne Gerät."""
import time

import cv2
import pytest

from kolophon_serienscan import kamera
from kolophon_serienscan.kamera import KeineKamera, Neuestes, kameras, oeffne, waehle
from kunstkamera import Kunstkamera


def sys_ordner(tmp_path, *geraete):
    for nummer, name, index in geraete:
        ordner = tmp_path / f"video{nummer}"
        ordner.mkdir()
        (ordner / "name").write_text(name + "\n")
        (ordner / "index").write_text(f"{index}\n")
    return tmp_path


def test_nur_die_bildgeraete_in_der_reihenfolge(tmp_path):
    wurzel = sys_ordner(tmp_path, (10, "Zehn", 0), (2, "Zwei", 0), (3, "Zwei", 1))
    assert kameras(wurzel) == [(2, "Zwei"), (10, "Zehn")]


def test_die_eingebaute_wird_nie_genommen(konfig):
    einstellung = konfig["kamera"]
    assert waehle([(0, "Integrated Camera"), (4, "USB Cam"), (6, "Logitech StreamCam")], einstellung)[0] == 6
    assert waehle([(0, "Integrated Camera"), (4, "USB Cam")], einstellung)[0] == 4
    with pytest.raises(KeineKamera):
        waehle([(0, "Integrated Camera")], einstellung)


def test_neuestes_haelt_das_juengste_bild_und_merkt_das_ende():
    quelle = Kunstkamera()
    strom = Neuestes(quelle)
    ende = time.monotonic() + 2
    while strom.nummer < 3 and time.monotonic() < ende:
        time.sleep(0.01)
    assert strom.nummer >= 3 and strom.bild.shape == (1080, 1920, 3)
    strom.ende()
    assert quelle.zu and strom.aus


@pytest.fixture
def geoeffnet(monkeypatch):
    """`cv2.VideoCapture` nachgestellt. Zurück: die geöffneten Kameras und was dabei gestellt wurde."""
    liste = []

    class Videogeraet(Kunstkamera):
        def __init__(self, nummer, schnittstelle):
            super().__init__()
            self.nummer, self.schnittstelle, self.zu = nummer, schnittstelle, nummer == 9
            liste.append(self)

    monkeypatch.setattr(kamera.cv2, "VideoCapture", Videogeraet)
    return liste


def test_geoeffnet_wird_mit_mjpg_in_der_aufloesung_aus_der_konfiguration(konfig, geoeffnet):
    einstellung = konfig["kamera"]
    quelle = oeffne(4, einstellung)
    assert quelle is geoeffnet[0] and (quelle.nummer, quelle.schnittstelle) == (4, cv2.CAP_V4L2)
    assert quelle.werte == {
        cv2.CAP_PROP_FOURCC: cv2.VideoWriter_fourcc(*"MJPG"),
        cv2.CAP_PROP_FRAME_WIDTH: einstellung["breite"],
        cv2.CAP_PROP_FRAME_HEIGHT: einstellung["hoehe"],
        cv2.CAP_PROP_FPS: einstellung["bilder_je_sekunde"],
    }


def test_ohne_nummer_wird_die_angesteckte_genommen(konfig, geoeffnet, monkeypatch):
    monkeypatch.setattr(kamera, "kameras", lambda: [(0, "Integrated Camera"), (6, "Logitech StreamCam")])
    assert oeffne(None, konfig["kamera"]).nummer == 6


def test_laesst_sich_die_kamera_nicht_oeffnen_steht_die_ursache_da(konfig, geoeffnet):
    with pytest.raises(KeineKamera, match="anderes Programm"):
        oeffne(9, konfig["kamera"])
