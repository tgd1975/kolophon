"""Auf welchem Weg die Texterkennung rechnet: der erste aus der Liste, der geht; fällt er aus, der nächste."""
import ctypes
import threading
from collections.abc import Callable, Sequence

# Angabe in config/serienscan.toml: Name im Protokoll, Gerät für OpenVINO (None: der Weg ohne OpenVINO)
WEGE = {
    "openvino-gpu": ("Grafikeinheit (OpenVINO)", "GPU"),
    "openvino-cpu": ("Prozessor (OpenVINO)", "CPU"),
    "onnxruntime": ("Prozessor (onnxruntime)", None),
}


def pruefe(wege) -> list[str]:
    if not isinstance(wege, list) or not wege or any(weg not in list(WEGE) for weg in wege):
        raise ValueError(f"lesen.ocr_wege in config/serienscan.toml geht so nicht: {wege!r}. Anzugeben ist "
                         f"eine Liste aus {', '.join(WEGE)}.")
    return wege


class Rueckfall:
    """`wege`: (Name, `baue()`), `baue()` liefert die Texterkennung. Scheitert ein Weg beim Bauen oder
    Lesen, liest der nächste dasselbe Bild, und zu ihm geht es nicht zurück. Scheitert der letzte, kommt
    seine Ausnahme durch."""

    def __init__(self, wege: Sequence[tuple[str, Callable[[], Callable]]]):
        self._wege = list(wege)
        self._leser: Callable | None = None
        self._genannt = False
        self._sperre = threading.Lock()  # Ein Netz verträgt nur eine Anfrage zugleich

    def __call__(self, bild):
        with self._sperre:
            while True:
                name, baue = self._wege[0]
                try:
                    if self._leser is None:
                        self._leser = baue()
                    ergebnis = self._leser(bild)
                except Exception as fehler:
                    if len(self._wege) == 1:
                        raise
                    del self._wege[0]
                    self._behalte_fuer_immer()
                    print(f"Texterkennung: {name} ist ausgefallen ({type(fehler).__name__}), "
                          f"weiter geht es mit {self._wege[0][0]}.", flush=True)
                    continue
                if not self._genannt:
                    self._genannt = True
                    print(f"Texterkennung: {name}.", flush=True)
                return ergebnis

    def _behalte_fuer_immer(self) -> None:
        """Den ausgefallenen Weg nie freigeben, auch nicht beim Beenden: Nach einem Hänger der Grafikeinheit
        rechnet OpenVINO dabei minutenlang und beendet dann mit einer C++-Ausnahme das ganze Programm."""
        if self._leser is not None:
            ctypes.pythonapi.Py_IncRef(ctypes.py_object(self._leser))
            self._leser = None
