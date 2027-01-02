"""Dieselben Modelle wie RapidOCR, gerechnet von OpenVINO: auf der Grafikeinheit oder dem Prozessor.

Der Prozessor nimmt jede Größe. Die Grafikeinheit übersetzt je Größe ein eigenes Netz, beim ersten Mal
dauert das Sekunden: Sie bekommt wenige feste Größen, der Rest des Felds bleibt leer.
"""
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path

import numpy as np

# Zeilen werden in diesen Breiten gelesen, breitere in Vielfachen der Stufe danach
_BREITEN = (320, 480, 640, 960, 1280, 1920, 2560, 3840)
_STUFE_DANACH = 1280


def zwischenspeicher(umgebung: Mapping[str, str] = os.environ) -> Path | None:
    """Für übersetzte Modelle, Ordner wie in `kolophon_lokal.einstellungen`: KOLOPHON_CACHE, sonst
    ~/.cache/kolophon. None, wenn dort nichts geschrieben werden kann."""
    genannt = umgebung.get("KOLOPHON_CACHE")
    ordner = Path(genannt).expanduser().resolve() if genannt else Path.home() / ".cache" / "kolophon"
    ordner /= "openvino"
    try:
        ordner.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=ordner):
            pass
    except OSError:
        return None
    return ordner


def _auf(wert: int, schritt: int) -> int:
    return -(-wert // schritt) * schritt


def breite_stufe(breite: int) -> int:
    return next((stufe for stufe in _BREITEN if stufe >= breite), _auf(breite, _STUFE_DANACH))


def leinwand(h: int, w: int, seite: int) -> tuple[int, int]:
    """Das Feld, in dem die Grafikeinheit Zeilen sucht: im Querformat 16:9, sonst quadratisch."""
    breit, quer = _auf(seite, 32), _auf(seite * 9 // 16, 32)
    if h <= quer and w <= breit:
        return quer, breit
    kante = _auf(max(h, w, breit), 32)
    return kante, kante


class _Netz:
    def __init__(self, core, datei: Path, geraet: str, faeden: int):
        self._core, self._geraet = core, geraet
        self._modell = core.read_model(str(datei))
        # f32: Mit halber Genauigkeit läse die Grafikeinheit anders als die übrigen Wege
        self._angaben = {"PERFORMANCE_HINT": "LATENCY", "INFERENCE_PRECISION_HINT": "f32"}
        if geraet == "CPU":
            self._angaben["INFERENCE_NUM_THREADS"] = faeden
        self._fertig: dict = {}  # je fester Größe, None: für alle

    def rechne(self, x: np.ndarray, form: tuple | None = None) -> np.ndarray:
        if form not in self._fertig:
            modell = self._modell.clone()
            if form:
                modell.reshape(list(form))
            self._fertig[form] = self._core.compile_model(modell, self._geraet, self._angaben).create_infer_request()
        anfrage = self._fertig[form]
        anfrage.infer({0: x})
        return anfrage.get_output_tensor(0).data.copy()


def _gefuellt(x: np.ndarray, form: tuple) -> np.ndarray:
    voll = np.zeros(form, np.float32)
    voll[tuple(map(slice, x.shape))] = x
    return voll


def ersetze(leser, geraet: str, faeden: int, seite: int, fest: bool | None = None) -> None:
    """Tauscht in einem `RapidOCR` die drei Netze aus; was davor und danach geschieht, bleibt seins.

    `fest`: nur feste Größen, ohne Angabe überall außer auf dem Prozessor.
    """
    # Vor dem Import: `import openvino` meldet sich sonst bei Google Analytics
    os.environ["OPENVINO_TELEMETRY_OPTOUT"] = "1"
    import openvino
    import rapidocr_onnxruntime

    core = openvino.Core()
    if not any(name.split(".")[0] == geraet for name in core.available_devices):
        raise RuntimeError(f"OpenVINO findet kein Gerät „{geraet}“.")
    if ordner := zwischenspeicher():
        core.set_property({"CACHE_DIR": str(ordner)})
    modelle = Path(rapidocr_onnxruntime.__file__).parent / "models"
    suche, richtung, lesen = (_Netz(core, modelle / f"{name}.onnx", geraet, faeden) for name in (
        "ch_PP-OCRv4_det_infer", "ch_ppocr_mobile_v2.0_cls_infer", "ch_PP-OCRv4_rec_infer"))
    zeilen_cls, zeilen_rec = leser.text_cls.cls_batch_num, leser.text_rec.rec_batch_num

    def frei(netz):
        return lambda x: [netz.rechne(x)]

    def suche_fest(x):
        *_, h, w = x.shape
        form = (1, 3, *leinwand(h, w, seite))
        return [suche.rechne(_gefuellt(x, form), form)[:, :, :h, :w]]

    def richtung_fest(x):
        form = (zeilen_cls, *x.shape[1:])
        return [richtung.rechne(_gefuellt(x, form), form)[:len(x)]]

    def lesen_fest(x):
        _, kanaele, h, w = x.shape
        form = (zeilen_rec, kanaele, h, breite_stufe(w))
        return [lesen.rechne(_gefuellt(x, form), form)[:len(x)]]

    if fest if fest is not None else geraet != "CPU":
        netze = suche_fest, richtung_fest, lesen_fest
    else:
        netze = frei(suche), frei(richtung), frei(lesen)
    leser.text_det.infer, leser.text_cls.infer, leser.text_rec.session = netze
