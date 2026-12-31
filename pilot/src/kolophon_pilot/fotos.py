"""Ein Foto: was für eine Datei es ist, und dieselbe Aufnahme ohne Metadaten."""
import io

from PIL import Image

from kolophon_pipeline import bilder

_FORMATE = {"jpg": "JPEG", "png": "PNG", "webp": "WEBP"}
_HEIC = {b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"mif1", b"msf1", b"avif"}


def art(daten: bytes) -> str | None:
    """Endung nach den ersten Bytes, sonst None."""
    if daten.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if daten.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if daten.startswith(b"RIFF") and daten[8:12] == b"WEBP":
        return "webp"
    return None


def ist_heic(daten: bytes) -> bool:
    return daten[4:8] == b"ftyp" and daten[8:12] in _HEIC


def pixel(daten: bytes) -> int | None:
    """Breite mal Höhe aus dem Kopf, ohne zu entpacken; None, wenn er sich nicht lesen lässt."""
    try:
        with Image.open(io.BytesIO(daten)) as bild:
            return bild.width * bild.height
    except Image.DecompressionBombError:
        return 2**62
    except Exception:  # Kaputte Metadaten werfen auch SyntaxError oder struct.error
        return None


def ohne_metadaten(daten: bytes, endung: str, pixel_hoechstens: int) -> bytes:
    """Neu geschrieben: richtig herum und ohne Ortsdaten oder andere Angaben, auch ohne Anhänge.

    Wirft `bilder.BildUnlesbar`.
    """
    bild = bilder.oeffnen(daten, pixel_hoechstens)
    puffer = io.BytesIO()
    bild.save(puffer, _FORMATE[endung], **({} if endung == "png" else {"quality": 95}))
    return puffer.getvalue()
