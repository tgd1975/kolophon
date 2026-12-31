"""Ausschneiden, Drehen und Verkleinern an Farbflächen mit bekannten Pixeln."""
import io

import pytest
from PIL import Image, ImageDraw

from kolophon_pipeline import bilder

ROT, GRUEN, BLAU, GELB, WEISS = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (255, 255, 255)


def _nah(pixel, farbe) -> bool:
    return all(abs(a - b) < 40 for a, b in zip(pixel, farbe))


def _bild(maße, *flaechen) -> Image.Image:
    bild = Image.new("RGB", maße, WEISS)
    zeichner = ImageDraw.Draw(bild)
    for rahmen, farbe in flaechen:
        zeichner.rectangle(rahmen, fill=farbe)
    return bild


def test_ausschnitt_nimmt_den_rahmen_als_anteile():
    bild = _bild((200, 100), ((100, 0, 199, 49), GRUEN))
    teil = bilder.ausschnitt(bild, x=0.5, y=0.0, breite=0.5, hoehe=0.5, winkel=90.0)  # liegend
    assert teil.size == (100, 50)
    assert all(_nah(teil.getpixel(p), GRUEN) for p in ((1, 1), (98, 48)))


def test_stehender_ruecken_wird_im_uhrzeigersinn_gelegt():
    """Unten steht dann links: Von unten nach oben laufende Schrift steht richtig."""
    bild = _bild((40, 200), ((0, 0, 39, 99), BLAU), ((0, 100, 39, 199), GELB))
    teil = bilder.ausschnitt(bild, 0.0, 0.0, 1.0, 1.0, winkel=0.0)
    assert teil.size == (200, 40)
    assert _nah(teil.getpixel((20, 20)), GELB) and _nah(teil.getpixel((180, 20)), BLAU)


@pytest.mark.parametrize("winkel", [12.0, -12.0])
def test_schiefer_ruecken_wird_aufgerichtet(winkel):
    gerade = _bild((600, 600), ((280, 100, 320, 299), BLAU), ((280, 300, 320, 500), GELB))
    # `winkel` ist im Uhrzeigersinn positiv, Pillow dreht dagegen
    schief = gerade.rotate(-winkel, resample=Image.Resampling.BICUBIC, fillcolor=WEISS)
    links, oben, rechts, unten = schief.point(lambda w: 255 - w).getbbox()
    teil = bilder.ausschnitt(schief, links / 600, oben / 600, (rechts - links) / 600,
                             (unten - oben) / 600, winkel=winkel)
    breite, hoehe = teil.size
    assert breite > 2 * hoehe
    assert _nah(teil.getpixel((int(breite * 0.2), hoehe // 2)), GELB)
    assert _nah(teil.getpixel((int(breite * 0.8), hoehe // 2)), BLAU)


def test_gewendet_dreht_um_180_grad():
    bild = _bild((100, 20), ((0, 0, 49, 19), ROT), ((50, 0, 99, 19), GRUEN))
    teil = bilder.oeffnen(bilder.gewendet(bilder.jpeg(bild), 10_000), 10_000)
    assert _nah(teil.getpixel((10, 10)), GRUEN) and _nah(teil.getpixel((90, 10)), ROT)


def test_oeffnen_richtet_nach_exif_auf():
    exif = Image.Exif()
    exif[0x0112] = 6  # Zum Anzeigen um 90 Grad im Uhrzeigersinn drehen
    ablage = io.BytesIO()
    _bild((40, 20), ((0, 0, 19, 19), ROT)).save(ablage, "JPEG", exif=exif, quality=95)
    bild = bilder.oeffnen(ablage.getvalue(), 10_000)
    assert bild.size == (20, 40) and not bild.info
    assert _nah(bild.getpixel((10, 5)), ROT) and _nah(bild.getpixel((10, 35)), WEISS)


def test_verkleinert_nur_was_zu_gross_ist():
    bild = _bild((1000, 500))
    assert bilder.verkleinert(bild, 100).size == (100, 50)
    assert bilder.verkleinert(bild, 1000) is bild and bild.size == (1000, 500)


def test_zu_viele_pixel_sind_unlesbar():
    with pytest.raises(bilder.BildUnlesbar):
        bilder.oeffnen(bilder.jpeg(_bild((100, 100))), 9_999)
