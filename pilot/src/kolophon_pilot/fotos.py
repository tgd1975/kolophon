"""Ein Foto: was für eine Datei es ist, und dieselbe Aufnahme ohne Metadaten."""
import io

from PIL import Image, ImageCms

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


def _in_srgb(bild: Image.Image, daten: bytes) -> Image.Image:
    """Ein Farbprofil (etwa Display P3) wird angewandt, weil es nicht mitkommt."""
    try:
        with Image.open(io.BytesIO(daten)) as quelle:
            profil, farben = quelle.info.get("icc_profile"), quelle.mode
        if profil and farben in ("RGB", "RGBA"):
            return ImageCms.profileToProfile(
                bild, ImageCms.ImageCmsProfile(io.BytesIO(profil)), ImageCms.createProfile("sRGB"),
                outputMode="RGB")
    except Exception:  # Ein kaputtes Profil ändert nichts an den Farben
        pass
    return bild


def ohne_metadaten(daten: bytes, endung: str, pixel_hoechstens: int) -> bytes:
    """Neu geschrieben: richtig herum und ohne Ortsdaten oder andere Angaben, auch ohne Anhänge.

    Wirft `bilder.BildUnlesbar`.
    """
    bild = _in_srgb(bilder.oeffnen(daten, pixel_hoechstens), daten)
    bild.info.clear()
    puffer = io.BytesIO()
    bild.save(puffer, _FORMATE[endung], **({} if endung == "png" else {"quality": 95}))
    return puffer.getvalue()
