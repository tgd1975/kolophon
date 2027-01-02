"""Die Modelle mit OpenVINO, auf dem Prozessor: Die Grafikeinheit braucht kein Test."""
import os
import subprocess
import sys

import numpy as np
import pytest

import bilder
from bilder import ISBN
from kolophon_serienscan import ocr_openvino
from kolophon_serienscan.aufdruck import isbns_im_text, rapidocr

KONFIG = {"faeden_ocr": 2, "ocr_seite": 1280, "ocr_wege": ["openvino-cpu"]}
BUCH = bilder.grau_rot(bilder.mittig(bilder.aufdruck("ISBN 978-3-00-000000-3")))


def texte(ocr, bild):
    return [text for _, text in ocr(bild)]


def test_openvino_liest_den_aufdruck(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("KOLOPHON_CACHE", str(tmp_path))
    assert isbns_im_text(texte(rapidocr(KONFIG), BUCH)) == {ISBN}
    assert capsys.readouterr().out == "Texterkennung: Prozessor (OpenVINO).\n"  # kein Rückfall
    assert any((tmp_path / "openvino").iterdir())  # übersetzte Modelle, außerhalb des Repositorys


def test_ohne_beschreibbaren_zwischenspeicher_geht_es_auch(monkeypatch, tmp_path, capsys):
    (tmp_path / "datei").write_text("")
    monkeypatch.setenv("KOLOPHON_CACHE", str(tmp_path / "datei"))
    assert isbns_im_text(texte(rapidocr(KONFIG), BUCH)) == {ISBN}
    assert capsys.readouterr().out == "Texterkennung: Prozessor (OpenVINO).\n"


def test_der_zwischenspeicher_folgt_kolophon_cache(tmp_path):
    assert ocr_openvino.zwischenspeicher({"KOLOPHON_CACHE": str(tmp_path)}) == tmp_path / "openvino"


def test_ohne_kolophon_cache_liegt_er_im_eigenen_ordner(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert ocr_openvino.zwischenspeicher({}) == tmp_path / ".cache" / "kolophon" / "openvino"


# Eigener Prozess: `import openvino` wirkt nur beim ersten Mal. Ohne Netz, auch wenn der Test scheitert
_LADEN = """
import socket
def zu(*a, **k): raise OSError("kein Netz im Test")
socket.socket.connect, socket.getaddrinfo = zu, zu
from rapidocr_onnxruntime import RapidOCR
from kolophon_serienscan.ocr_openvino import ersetze
ersetze(RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1), "CPU", 1, 1280)
"""


def test_openvino_meldet_niemandem_etwas(tmp_path):
    """Ohne Abschalten schickt `import openvino` eine Meldung an Google und legt dafür ~/intel an."""
    umgebung = {name: wert for name, wert in os.environ.items()
                if name not in ("CI", "TF_BUILD", "JENKINS_URL", "OPENVINO_TELEMETRY_OPTOUT")}
    subprocess.run([sys.executable, "-c", _LADEN], check=True, timeout=120,
                   env={**umgebung, "HOME": str(tmp_path), "KOLOPHON_CACHE": str(tmp_path / "cache")})
    assert not (tmp_path / "intel").exists()


def test_ein_geraet_das_fehlt_ist_ein_fehler_beim_aufbau():
    with pytest.raises(RuntimeError, match="GIBTSNICHT"):
        ocr_openvino.ersetze(object(), "GIBTSNICHT", 1, 1280)


def test_die_felder_fuer_die_grafikeinheit():
    assert ocr_openvino.leinwand(704, 1280, 1280) == (736, 1280)  # das ganze Kamerabild
    assert ocr_openvino.leinwand(192, 640, 1280) == (736, 1280)  # der Ausschnitt einer Zeile
    assert ocr_openvino.leinwand(1280, 736, 1280) == (1280, 1280)  # hochkant
    assert [ocr_openvino.breite_stufe(b) for b in (100, 320, 321, 3840, 3841, 6000)] == [
        320, 320, 480, 3840, 5120, 6400]


def test_feste_groessen_rechnen_auch_sehr_breite_zeilen(monkeypatch, tmp_path):
    """Das Netz der Grafikeinheit, hier auf dem Prozessor: sechs Zeilen zu fester Breite, auch sehr breite."""
    from rapidocr_onnxruntime import RapidOCR

    monkeypatch.setenv("KOLOPHON_CACHE", str(tmp_path))
    leser = RapidOCR(intra_op_num_threads=2, inter_op_num_threads=1)
    ocr_openvino.ersetze(leser, "CPU", 2, 1280, fest=True)
    feld = np.random.default_rng(1).random((1, 3, 192, 640), np.float32)
    assert leser.text_det.infer(feld)[0].shape == (1, 1, 192, 640)
    zeilen = np.zeros((2, 3, 48, 4000), np.float32)
    assert leser.text_rec.session(zeilen)[0].shape[:2] == (2, 5120 // 8)
    assert leser.text_cls.infer(np.zeros((2, 3, 48, 192), np.float32))[0].shape == (2, 2)
    assert isbns_im_text([text for _, text, *_ in leser(np.dstack([BUCH] * 3))[0]]) == {ISBN}
