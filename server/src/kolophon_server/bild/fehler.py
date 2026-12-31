"""Warum ein Bild abgewiesen wird. Der Code ist der des Vertrags."""


class Bildfehler(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def kein_bild() -> Bildfehler:
    return Bildfehler("typ_nicht_unterstuetzt")


def zu_gross() -> Bildfehler:
    return Bildfehler("zu_gross")


def ort() -> Bildfehler:
    return Bildfehler("ortsdaten_enthalten")
