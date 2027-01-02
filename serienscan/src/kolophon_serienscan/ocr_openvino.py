"""Dieselben Modelle wie RapidOCR, gerechnet von OpenVINO auf dem Prozessor."""
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path

import numpy as np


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


def ersetze(leser, faeden: int) -> None:
    """Tauscht in einem `RapidOCR` die drei Netze aus; was davor und danach geschieht, bleibt seins."""
    # Vor dem Import: `import openvino` meldet sich sonst bei Google Analytics
    os.environ["OPENVINO_TELEMETRY_OPTOUT"] = "1"
    import openvino
    import rapidocr_onnxruntime

    core = openvino.Core()
    if ordner := zwischenspeicher():
        core.set_property({"CACHE_DIR": str(ordner)})
    modelle = Path(rapidocr_onnxruntime.__file__).parent / "models"
    # f32 wie bei onnxruntime: Mit halber Genauigkeit läsen die beiden Wege verschieden
    angaben = {"PERFORMANCE_HINT": "LATENCY", "INFERENCE_PRECISION_HINT": "f32",
               "INFERENCE_NUM_THREADS": faeden,
               # Sonst behält OpenVINO zu jeder Zeilenbreite, die vorkam, ein paar MB, und fast jede ist neu
               "CPU_RUNTIME_CACHE_CAPACITY": 0}

    def netz(name: str):
        modell = core.read_model(str(modelle / f"{name}.onnx"))
        anfrage = core.compile_model(modell, "CPU", angaben).create_infer_request()

        def rechne(x: np.ndarray) -> list[np.ndarray]:
            anfrage.infer({0: x})
            return [anfrage.get_output_tensor(0).data.copy()]

        return rechne

    leser.text_det.infer = netz("ch_PP-OCRv4_det_infer")
    leser.text_cls.infer = netz("ch_ppocr_mobile_v2.0_cls_infer")
    leser.text_rec.session = netz("ch_PP-OCRv4_rec_infer")
