"""WebP: Maße aus den Bildköpfen, Ortsdaten in den Abschnitten EXIF und XMP."""
from .fehler import kein_bild, ort
from .orte import pruefe_exif, pruefe_xmp


def masse(daten: bytes, pruefe_miniatur) -> tuple[int, int]:
    ende = 8 + int.from_bytes(daten[4:8], "little")
    if ende > len(daten) or ende < 12:
        raise kein_bild()
    if ende < len(daten):
        raise ort()  # was hinter dem Ende hängt, wird nicht geprüft
    stelle, breite, hoehe, bild = 12, 0, 0, False
    while stelle + 8 <= ende:
        typ = daten[stelle : stelle + 4]
        laenge = int.from_bytes(daten[stelle + 4 : stelle + 8], "little")
        inhalt = daten[stelle + 8 : stelle + 8 + laenge]
        if len(inhalt) != laenge or stelle + 8 + laenge > ende:
            raise kein_bild()
        stelle += 8 + laenge + laenge % 2
        groesse = None
        if typ == b"VP8X" and laenge >= 10:
            groesse = (
                int.from_bytes(inhalt[4:7], "little") + 1,
                int.from_bytes(inhalt[7:10], "little") + 1,
            )
        elif typ == b"VP8 " and inhalt[3:6] == b"\x9d\x01\x2a" and laenge >= 10:
            groesse = (
                int.from_bytes(inhalt[6:8], "little") & 0x3FFF,
                int.from_bytes(inhalt[8:10], "little") & 0x3FFF,
            )
            bild = True
        elif typ == b"VP8L" and inhalt[:1] == b"\x2f" and laenge >= 5:
            bits = int.from_bytes(inhalt[1:5], "little")
            groesse = (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
            bild = True
        elif typ in (b"ANIM", b"ANMF", b"VP8X", b"VP8 ", b"VP8L"):
            raise kein_bild()
        elif typ == b"EXIF":
            pruefe_exif(inhalt.removeprefix(b"Exif\x00\x00"), pruefe_miniatur)
        elif typ == b"XMP ":
            pruefe_xmp(inhalt)
        if groesse:
            breite, hoehe = max(breite, groesse[0]), max(hoehe, groesse[1])
    if stelle < ende:
        raise kein_bild()  # ein Rest, der kein Abschnitt ist
    if not bild or not breite or not hoehe:
        raise kein_bild()
    return breite, hoehe
