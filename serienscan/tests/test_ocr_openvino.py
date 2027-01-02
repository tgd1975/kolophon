"""Die Modelle mit OpenVINO, auf dem Prozessor."""
import os
import subprocess
import sys

import bilder
from bilder import ISBN
from kolophon_serienscan import ocr_openvino
from kolophon_serienscan.aufdruck import isbns_im_text, rapidocr

KONFIG = {"faeden_ocr": 2, "ocr_seite": 1280, "ocr_wege": ["openvino"]}
BUCH = bilder.grau_rot(bilder.mittig(bilder.aufdruck("ISBN 978-3-00-000000-3")))


def texte(ocr, bild):
    return [text for _, text in ocr(bild)]


def test_openvino_liest_den_aufdruck(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("KOLOPHON_CACHE", str(tmp_path))
    assert isbns_im_text(texte(rapidocr(KONFIG), BUCH)) == {ISBN}
    assert capsys.readouterr().out == "Texterkennung: OpenVINO.\n"  # kein Rückfall
    assert any((tmp_path / "openvino").iterdir())  # übersetzte Modelle, außerhalb des Repositorys


def test_ohne_beschreibbaren_zwischenspeicher_geht_es_auch(monkeypatch, tmp_path, capsys):
    (tmp_path / "datei").write_text("")
    monkeypatch.setenv("KOLOPHON_CACHE", str(tmp_path / "datei"))
    assert isbns_im_text(texte(rapidocr(KONFIG), BUCH)) == {ISBN}
    assert capsys.readouterr().out == "Texterkennung: OpenVINO.\n"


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
ersetze(RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1), 1)
"""


def test_openvino_meldet_niemandem_etwas(tmp_path):
    """Ohne Abschalten schickt `import openvino` eine Meldung an Google und legt dafür ~/intel an."""
    umgebung = {name: wert for name, wert in os.environ.items()
                if name not in ("CI", "TF_BUILD", "JENKINS_URL", "OPENVINO_TELEMETRY_OPTOUT")}
    subprocess.run([sys.executable, "-c", _LADEN], check=True, timeout=120,
                   env={**umgebung, "HOME": str(tmp_path), "KOLOPHON_CACHE": str(tmp_path / "cache")})
    assert not (tmp_path / "intel").exists()
