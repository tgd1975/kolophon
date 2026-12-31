"""Typ aus den ersten Bytes, Pixelgrenze vor dem Entpacken, keine Ortsdaten."""
import random
import struct
import zlib

import pytest

from bildbau import XMP_KOPF, XMP_MEHR, jpeg, png, tiff, webp, xmp
from kolophon_server.bild import Bildfehler, pruefe_bild

PIXEL = 1_000_000
GPS = [1, 2, 3, 4]  # Breite und Länge samt Richtung
ORT_XMP = xmp('exif:GPSLatitude="12,0.0N"')


def grund(daten, pixel=PIXEL):
    with pytest.raises(Bildfehler) as fehler:
        pruefe_bild(daten, pixel)
    return fehler.value.code


@pytest.mark.parametrize("daten, endung, medientyp", [
    (jpeg(40, 30), "jpg", "image/jpeg"),
    (png(40, 30), "png", "image/png"),
    (webp(40, 30), "webp", "image/webp"),
    (webp(40, 30, form="VP8 "), "webp", "image/webp"),
    (webp(40, 30, form="VP8X"), "webp", "image/webp"),
])
def test_erlaubte_typen_mit_massen(daten, endung, medientyp):
    art = pruefe_bild(daten, PIXEL)
    assert (art.endung, art.medientyp, art.breite, art.hoehe) == (endung, medientyp, 40, 30)


@pytest.mark.parametrize("daten", [
    b"", b"GIF89a\x01\x00\x01\x00", b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"%PDF-1.7",
    b"\xff\xd8\xff", b"\xff\xd8\xff\xd9", b"\x89PNG\r\n\x1a\n", b"RIFF\x04\x00\x00\x00WEBP",
    png()[:30], jpeg(0, 30), png(40, 0),
])
def test_anderes_und_kaputtes_wird_abgewiesen(daten):
    assert grund(daten) == "typ_nicht_unterstuetzt"


@pytest.mark.parametrize("daten", [
    png(60_000, 60_000), jpeg(2000, 2000), webp(2000, 2000), webp(2000, 2000, form="VP8X"),
])
def test_zu_viele_pixel_werden_aus_dem_kopf_erkannt(daten):
    assert grund(daten) == "zu_gross"


def test_pixelgrenze_ist_genau():
    assert pruefe_bild(jpeg(100, 100), 10_000)
    assert grund(jpeg(100, 101), 10_000) == "zu_gross"


@pytest.mark.parametrize("ordnung", ["<", ">"])
def test_gps_in_exif_in_jedem_format(ordnung):
    exif = tiff(ordnung, gps=GPS)
    assert grund(jpeg(exif=exif)) == "ortsdaten_enthalten"
    assert grund(png(zusatz=[(b"eXIf", exif)])) == "ortsdaten_enthalten"
    assert grund(webp(form="VP8X", zusatz=[(b"EXIF", exif)])) == "ortsdaten_enthalten"
    assert grund(webp(form="VP8X", zusatz=[(b"EXIF", b"Exif\x00\x00" + exif)])) == "ortsdaten_enthalten"


def test_exif_ohne_ort_ist_erlaubt():
    exif = tiff()
    assert pruefe_bild(jpeg(exif=exif), PIXEL)
    assert pruefe_bild(png(zusatz=[(b"eXIf", exif)]), PIXEL)
    assert pruefe_bild(webp(form="VP8X", zusatz=[(b"EXIF", exif)]), PIXEL)
    # nur die Versionsnummer des GPS-Verzeichnisses verrät keinen Ort
    assert pruefe_bild(jpeg(exif=tiff(gps=[0])), PIXEL)
    assert pruefe_bild(jpeg(exif=tiff(miniatur=jpeg(8, 8))), PIXEL)


def test_gps_im_zweiten_verzeichnis_und_in_der_miniatur():
    assert grund(jpeg(exif=tiff(ifd1_gps=GPS))) == "ortsdaten_enthalten"
    assert grund(jpeg(exif=tiff(miniatur=jpeg(8, 8, exif=tiff(gps=GPS))))) == "ortsdaten_enthalten"


@pytest.mark.parametrize("exif", [b"kaputt!!", tiff(gps=GPS)[:30], b"II*\x00\xff\xff\xff\xff"])
def test_unlesbares_exif_gilt_als_verdaechtig(exif):
    assert grund(jpeg(exif=exif)) == "ortsdaten_enthalten"


@pytest.mark.parametrize("text", [
    ORT_XMP,
    xmp('foo:GPSLongitude="1,0.0E"'),
    "<x><exif:GPSAltitude>12</exif:GPSAltitude></x>",
    xmp('photoshop:City="Erfunden"'),
    xmp('Iptc4xmpCore:Location="Erfunden"'),
    "<x><Iptc4xmpExt:LocationCreated/></x>",
])
def test_ort_in_xmp(text):
    assert grund(jpeg(app1=[XMP_KOPF + text.encode()])) == "ortsdaten_enthalten"
    assert grund(webp(form="VP8X", zusatz=[(b"XMP ", text.encode())])) == "ortsdaten_enthalten"
    itxt = b"XML:com.adobe.xmp\x00\x00\x00\x00\x00" + text.encode()
    assert grund(png(zusatz=[(b"iTXt", itxt)])) == "ortsdaten_enthalten"


def test_xmp_in_utf16_und_in_stuecken():
    assert grund(jpeg(app1=[XMP_KOPF + ORT_XMP.encode("utf-16")])) == "ortsdaten_enthalten"
    text = ORT_XMP.encode()
    mitte = text.index(b"GPSLat") + 2
    stuecke = [
        XMP_MEHR + b"A" * 32 + struct.pack(">II", len(text), stelle) + teil
        for stelle, teil in ((mitte, text[mitte:]), (0, text[:mitte]))
    ]
    assert grund(jpeg(app1=stuecke)) == "ortsdaten_enthalten"


def test_xmp_ohne_ort_ist_erlaubt():
    text = xmp('xmlns:hdrgm="http://ns.adobe.com/hdr-gain-map/1.0/" hdrgm:Version="1.0"')
    assert pruefe_bild(jpeg(app1=[XMP_KOPF + text.encode()]), PIXEL)


def test_komprimierte_texte_im_png():
    packen = zlib.compress
    ztxt = b"XML:com.adobe.xmp\x00\x00" + packen(ORT_XMP.encode())
    itxt = b"XML:com.adobe.xmp\x00\x01\x00\x00\x00" + packen(ORT_XMP.encode())
    hexa = (b"Exif\x00\x00" + tiff(gps=GPS)).hex().encode()
    profil = b"Raw profile type exif\x00\x00" + packen(b"\nexif\n      99\n" + hexa + b"\n")
    assert grund(png(zusatz=[(b"zTXt", ztxt)])) == "ortsdaten_enthalten"
    assert grund(png(zusatz=[(b"iTXt", itxt)])) == "ortsdaten_enthalten"
    assert grund(png(zusatz=[(b"zTXt", profil)])) == "ortsdaten_enthalten"
    assert grund(png(zusatz=[(b"tEXt", b"exif:GPSLatitude\x0012/1")])) == "ortsdaten_enthalten"
    assert pruefe_bild(png(zusatz=[(b"zTXt", b"Comment\x00\x00" + packen(b"harmlos"))]), PIXEL)


def test_zu_grosser_gepackter_text_wird_nicht_ganz_entpackt():
    bombe = b"Comment\x00\x00" + zlib.compress(b"\x00" * 50_000_000, 9)
    assert grund(png(zusatz=[(b"zTXt", bombe)])) == "zu_gross"
    haelfte = b"Comment\x00\x00" + zlib.compress(b"a" * 600_000, 9)
    assert grund(png(zusatz=[(b"zTXt", haelfte), (b"zTXt", haelfte)])) == "zu_gross"


def test_ort_hinter_dem_ende_des_bilds():
    zweites = jpeg(8, 8, exif=tiff(gps=GPS))
    assert grund(jpeg(anhang=zweites)) == "ortsdaten_enthalten"
    film = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 16 + b"\x00\x00\x00\x1e\xa9xyz+12.0+013.0/"
    assert grund(jpeg(anhang=film)) == "ortsdaten_enthalten"
    assert pruefe_bild(jpeg(anhang=jpeg(8, 8)), PIXEL)
    assert grund(jpeg(spaet=[XMP_KOPF + ORT_XMP.encode()])) == "ortsdaten_enthalten"


@pytest.mark.parametrize("form", ["ANIM", "acTL"])
def test_animationen_werden_abgewiesen(form):
    if form == "ANIM":
        daten = webp(form="VP8X", zusatz=[(b"ANIM", b"\x00" * 6)])
    else:
        daten = png(zusatz=[(b"acTL", b"\x00" * 8)])
    assert grund(daten) == "typ_nicht_unterstuetzt"


def test_verstuemmelte_dateien_werfen_nur_bildfehler():
    zufall = random.Random(20301)
    vorlagen = [
        jpeg(exif=tiff(gps=GPS, miniatur=jpeg(8, 8)), app1=[XMP_KOPF + ORT_XMP.encode()]),
        png(zusatz=[(b"eXIf", tiff(gps=GPS)), (b"zTXt", b"k\x00\x00" + zlib.compress(b"x" * 99))]),
        webp(form="VP8X", zusatz=[(b"EXIF", tiff(">")), (b"XMP ", ORT_XMP.encode())]),
    ]
    for _ in range(4000):
        daten = bytearray(zufall.choice(vorlagen))
        for _ in range(zufall.randint(1, 8)):
            daten[zufall.randrange(len(daten))] = zufall.randrange(256)
        if zufall.random() < 0.3:
            daten = daten[: zufall.randrange(len(daten))]
        try:
            pruefe_bild(bytes(daten), PIXEL)
        except Bildfehler:
            pass


def test_miniatur_in_der_miniatur_gilt_als_verdaechtig():
    eine = jpeg(8, 8, exif=tiff(miniatur=jpeg(4, 4)))
    assert grund(jpeg(exif=tiff(miniatur=eine))) == "ortsdaten_enthalten"
