"""Die Modelle mit OpenVINO, auf dem Prozessor."""
import os
import subprocess
import sys

import numpy as np
import pytest

import bilder
from bilder import ANDERE, ISBN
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


def test_alle_drei_netze_rechnet_openvino_und_nur_auf_dem_prozessor(monkeypatch, tmp_path):
    """Sonst stünde „OpenVINO“ in der Ausgabe, und ein Netz rechnete doch onnxruntime. Oder die
    Grafikeinheit: Sie blieb beim Messen hängen, deshalb rechnet auch dieser Test nie auf ihr."""
    monkeypatch.setenv("KOLOPHON_CACHE", str(tmp_path))
    monkeypatch.setenv("OPENVINO_TELEMETRY_OPTOUT", "1")  # vor dem Import hier
    import openvino
    from rapidocr_onnxruntime.utils.infer_engine import OrtInferSession

    def zu(*_):
        raise AssertionError("onnxruntime rechnet mit")

    angaben, uebersetze = [], openvino.Core.compile_model

    def merke(core, modell, geraet, angabe):
        angaben.append((geraet, angabe["INFERENCE_NUM_THREADS"], angabe["INFERENCE_PRECISION_HINT"],
                        angabe["CPU_RUNTIME_CACHE_CAPACITY"]))
        return uebersetze(core, modell, "CPU", angabe)

    monkeypatch.setattr(OrtInferSession, "__call__", zu)
    monkeypatch.setattr(openvino.Core, "compile_model", merke)
    assert isbns_im_text(texte(rapidocr(KONFIG), BUCH)) == {ISBN}
    assert angaben == [("CPU", KONFIG["faeden_ocr"], "f32", 0)] * 3  # 0: sonst wächst der Speicher


def test_beide_wege_lesen_dieselben_zeilen(monkeypatch, tmp_path):
    """Auch eine auf dem Kopf stehende: Dafür ist das mittlere Netz da."""
    monkeypatch.setenv("KOLOPHON_CACHE", str(tmp_path))
    kopfueber = np.rot90(bilder.aufdruck("ISBN 978-3-00-000001-0"), 2)
    seite = bilder.grau_rot(bilder.kamerabild(
        (bilder.aufdruck("ISBN 978-3-00-000000-3"), 200, 150), (kopfueber, 900, 500),
        (bilder.aufdruck("Ein Verlag, 1. Auflage 1999", groesse=28), 300, 850)))
    openvino, onnxruntime = (texte(rapidocr({**KONFIG, "ocr_wege": [weg]}), seite)
                             for weg in ("openvino", "onnxruntime"))
    assert openvino == onnxruntime and isbns_im_text(openvino) == {ISBN, ANDERE}


def test_faellt_openvino_beim_lesen_aus_liest_onnxruntime_weiter(monkeypatch, tmp_path, capsys):
    """Beide Wege hintereinander, wie in der Konfiguration: Das zweite Bild scheitert mittendrin."""
    monkeypatch.setenv("KOLOPHON_CACHE", str(tmp_path))
    ersetze = ocr_openvino.ersetze

    def bald_kaputt(leser, faeden):
        ersetze(leser, faeden)
        rechne, male = leser.text_rec.session, []

        def einmal(x):
            male.append(1)
            if len(male) > 1:
                raise RuntimeError("rechnet nicht")
            return rechne(x)

        leser.text_rec.session = einmal

    monkeypatch.setattr(ocr_openvino, "ersetze", bald_kaputt)
    ocr = rapidocr({**KONFIG, "ocr_wege": ["openvino", "onnxruntime"]})
    assert [isbns_im_text(texte(ocr, BUCH)) for _ in range(3)] == [{ISBN}] * 3
    assert capsys.readouterr().out.splitlines() == [
        "Texterkennung: OpenVINO.",
        "Texterkennung: OpenVINO ist ausgefallen (RuntimeError), weiter geht es mit onnxruntime."]


def test_ohne_beschreibbaren_zwischenspeicher_geht_es_auch(monkeypatch, tmp_path, capsys):
    (tmp_path / "datei").write_text("")
    monkeypatch.setenv("KOLOPHON_CACHE", str(tmp_path / "datei"))
    assert isbns_im_text(texte(rapidocr(KONFIG), BUCH)) == {ISBN}
    assert capsys.readouterr().out == "Texterkennung: OpenVINO.\n"


def test_der_zwischenspeicher_folgt_kolophon_cache(tmp_path):
    assert ocr_openvino.zwischenspeicher({"KOLOPHON_CACHE": str(tmp_path)}) == tmp_path / "openvino"


@pytest.mark.skipif(os.geteuid() == 0, reason="root darf überall schreiben")
def test_in_einem_nur_lesbaren_ordner_gibt_es_keinen(tmp_path):
    (tmp_path / "openvino").mkdir(mode=0o500)  # etwa von einem Lauf als anderer Benutzer
    assert ocr_openvino.zwischenspeicher({"KOLOPHON_CACHE": str(tmp_path)}) is None


def test_ohne_kolophon_cache_liegt_er_im_eigenen_ordner(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert ocr_openvino.zwischenspeicher({}) == tmp_path / ".cache" / "kolophon" / "openvino"


# Eigener Prozess: `import openvino` wirkt nur beim ersten Mal. Ohne Netz, auch wenn der Test scheitert.
# Gemeldet wird in einem Faden, der Fehler verschluckt, spätestens beim Beenden: Die Prüfung ist zuerst
# angemeldet und läuft deshalb zuletzt
_LADEN = """
import atexit, os, socket
versuche = []
atexit.register(lambda: versuche and os._exit(3))
def zu(*a, **k):
    versuche.append(a)
    raise OSError("kein Netz im Test")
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
