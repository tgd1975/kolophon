"""Prüft ein hochgeladenes Bild, ohne es zu entpacken."""
from dataclasses import dataclass

from . import jpeg, png, webp
from .fehler import Bildfehler, kein_bild, zu_gross

__all__ = ["Bildart", "Bildfehler", "MEDIENTYPEN", "pruefe_bild"]

MEDIENTYPEN = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


@dataclass(frozen=True)
class Bildart:
    endung: str
    breite: int
    hoehe: int

    @property
    def medientyp(self) -> str:
        return MEDIENTYPEN[self.endung]


def pruefe_bild(daten: bytes, hoechstens_pixel: int) -> Bildart:
    """Typ aus den ersten Bytes, Maße aus dem Kopf, keine Ortsdaten. Wirft Bildfehler."""
    if daten.startswith(b"\xff\xd8\xff"):
        endung, (breite, hoehe) = "jpg", jpeg.masse(daten)
    elif daten.startswith(b"\x89PNG\r\n\x1a\n"):
        endung, (breite, hoehe) = "png", png.masse(daten, jpeg.pruefe_miniatur)
    elif daten.startswith(b"RIFF") and daten[8:12] == b"WEBP":
        endung, (breite, hoehe) = "webp", webp.masse(daten, jpeg.pruefe_miniatur)
    else:
        raise kein_bild()
    if breite * hoehe > hoechstens_pixel:
        raise zu_gross()
    return Bildart(endung, breite, hoehe)
