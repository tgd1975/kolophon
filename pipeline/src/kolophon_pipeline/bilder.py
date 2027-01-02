"""Bilder öffnen, freistellen, verkleinern. Jedes erzeugte Bild ist ein JPEG ohne Metadaten,
also auch ohne Ortsdaten; die Originale bleiben, wie sie sind.
"""
import io
import math

from PIL import Image, ImageOps

# Ein JPEG fasst 65 535 Pixel je Kante. So bleibt auch ein gedrehter Ausschnitt (Diagonale) darunter.
_KANTE_HOECHSTENS = 32_000


class BildUnlesbar(Exception):
    pass


def oeffnen(daten: bytes, pixel_hoechstens: int) -> Image.Image:
    """Richtig herum (EXIF-Ausrichtung angewandt), in RGB und ohne Metadaten."""
    try:
        bild = Image.open(io.BytesIO(daten), formats=("JPEG", "PNG", "WEBP"))
        if bild.width * bild.height > pixel_hoechstens or max(bild.size) > _KANTE_HOECHSTENS:
            raise BildUnlesbar("zu groß")
        bild = ImageOps.exif_transpose(bild).convert("RGB")
    except BildUnlesbar:
        raise
    except Exception as fehler:  # Kaputte Metadaten werfen auch SyntaxError oder struct.error
        raise BildUnlesbar(type(fehler).__name__) from None
    bild.info.clear()
    return bild


def jpeg(bild: Image.Image) -> bytes:
    puffer = io.BytesIO()
    bild.save(puffer, "JPEG", quality=90)
    return puffer.getvalue()


def verkleinert(bild: Image.Image, kante: int) -> Image.Image:
    if max(bild.size) <= kante:
        return bild
    kopie = bild.copy()
    kopie.thumbnail((kante, kante), Image.Resampling.LANCZOS)
    return kopie


def ausschnitt(bild: Image.Image, x: float, y: float, breite: float, hoehe: float,
               winkel: float) -> Image.Image:
    """Der Rücken im Rahmen, waagrecht gedreht.

    Ein stehender Rücken wird um `winkel` aufgerichtet und im Uhrzeigersinn gelegt, sodass von unten
    nach oben laufende Schrift richtig herum steht. Ein liegender wird nur waagrecht ausgerichtet.
    """
    links, oben = math.floor(x * bild.width), math.floor(y * bild.height)
    links, oben = min(links, bild.width - 1), min(oben, bild.height - 1)
    rechts = max(math.ceil((x + breite) * bild.width), links + 1)
    unten = max(math.ceil((y + hoehe) * bild.height), oben + 1)
    teil = bild.crop((links, oben, min(rechts, bild.width), min(unten, bild.height)))
    steht = abs(winkel) < 45
    # Pillow dreht gegen den Uhrzeigersinn; `winkel` ist im Uhrzeigersinn positiv
    drehung = winkel if steht else winkel - math.copysign(90, winkel)
    if drehung:
        teil = teil.rotate(drehung, resample=Image.Resampling.BICUBIC, expand=True)
    return teil.transpose(Image.Transpose.ROTATE_270) if steht else teil


def untereinander(oben: bytes, unten: bytes, pixel_hoechstens: int, kante: int) -> bytes:
    """Zwei Rücken in einem Bild, gleich breit, dazwischen ein grauer Streifen. Wirft `BildUnlesbar`."""
    teile = [oeffnen(oben, pixel_hoechstens), oeffnen(unten, pixel_hoechstens)]
    # Die Länge eines Rückens ist die Höhe des Buchs: Gleich lang nimmt den Abstand der Kamera heraus
    breite = min(kante, max(t.width for t in teile))
    teile = [t.resize((breite, max(1, round(t.height * breite / t.width))), Image.Resampling.LANCZOS)
             for t in teile]
    streifen = max(4, breite // 80)
    bild = Image.new("RGB", (breite, sum(t.height for t in teile) + streifen), (128, 128, 128))
    bild.paste(teile[0], (0, 0))
    bild.paste(teile[1], (0, teile[0].height + streifen))
    return jpeg(verkleinert(bild, kante))


def gewendet(daten: bytes, pixel_hoechstens: int) -> bytes:
    """Der Ausschnitt um 180 Grad, für die andere Leserichtung."""
    return jpeg(oeffnen(daten, pixel_hoechstens).transpose(Image.Transpose.ROTATE_180))
