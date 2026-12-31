"""PNG: Maße aus IHDR, Ortsdaten in eXIf und in Textabschnitten."""
import zlib

from .fehler import kein_bild, ort, zu_gross
from .iptc import PHOTOSHOP, pruefe_iptc
from .orte import pruefe_exif, pruefe_xmp

# Alle Texte eines Bildes zusammen, entpackt, höchstens so viele Bytes
_HOECHSTENS_TEXT = 1_000_000
_ANFANG_IPTC = (PHOTOSHOP, b"8BIM", b"\x1c\x01", b"\x1c\x02")


def masse(daten: bytes, pruefe_miniatur) -> tuple[int, int]:
    stelle, groesse, pixeldaten, uebrig = 8, None, False, _HOECHSTENS_TEXT
    while True:
        laenge = int.from_bytes(daten[stelle : stelle + 4], "big")
        typ = daten[stelle + 4 : stelle + 8]
        inhalt = daten[stelle + 8 : stelle + 8 + laenge]
        if len(typ) != 4 or len(inhalt) != laenge or stelle + 12 + laenge > len(daten):
            raise kein_bild()
        stelle += 12 + laenge
        if groesse is None:
            if typ != b"IHDR" or laenge != 13:
                raise kein_bild()
            groesse = int.from_bytes(inhalt[:4], "big"), int.from_bytes(inhalt[4:8], "big")
            if not all(groesse):
                raise kein_bild()
        elif typ in (b"IHDR", b"acTL", b"fcTL"):
            raise kein_bild()
        elif typ == b"IDAT":
            pixeldaten = True
        elif typ == b"eXIf":
            pruefe_exif(inhalt.removeprefix(b"Exif\x00\x00"), pruefe_miniatur)
        elif typ in (b"tEXt", b"zTXt", b"iTXt"):
            uebrig -= _pruefe_text(typ, inhalt, uebrig, pruefe_miniatur)
        elif typ == b"IEND":
            break
    if stelle != len(daten):
        raise ort()  # was hinter dem Ende hängt, wird nicht geprüft
    if not pixeldaten:
        raise kein_bild()
    return groesse


def _pruefe_text(typ: bytes, inhalt: bytes, uebrig: int, pruefe_miniatur) -> int:
    """Prüft einen Textabschnitt und sagt, wie viele Bytes sein Text hat."""
    name, _, rest = inhalt.partition(b"\x00")
    if typ == b"zTXt":
        rest = _entpacke(rest[1:], uebrig)
    elif typ == b"iTXt":
        gepackt = rest[:1] == b"\x01"
        rest = rest[2:].split(b"\x00", 2)[-1]  # Sprache und übersetzter Name
        if gepackt:
            rest = _entpacke(rest, uebrig)
    if len(rest) > uebrig:
        raise zu_gross()
    pruefe_xmp(name + b" " + rest)
    if name.startswith(b"Raw profile type"):
        _pruefe_rohprofil(name, rest, pruefe_miniatur)
    return len(rest)


def _pruefe_rohprofil(name: bytes, text: bytes, pruefe_miniatur) -> None:
    """EXIF, IPTC oder XMP als Hexziffern: Name, Länge und Ziffern, je auf eigenen Zeilen."""
    zeilen = text.lstrip().split(b"\n", 2)
    try:
        profil = bytes.fromhex(b"".join(zeilen[2].split()).decode("ascii"))
    except (IndexError, ValueError):
        raise ort() from None
    if profil.startswith(b"Exif\x00"):
        pruefe_exif(profil[6:], pruefe_miniatur)
    elif profil.startswith((b"II*\x00", b"MM\x00*")):
        pruefe_exif(profil, pruefe_miniatur)
    elif name.lower().endswith((b"iptc", b"8bim")) or profil.startswith(_ANFANG_IPTC):
        pruefe_iptc(profil, pruefe_miniatur)
    else:
        pruefe_xmp(profil)


def _entpacke(daten: bytes, hoechstens: int) -> bytes:
    entpacker = zlib.decompressobj()
    try:
        text = entpacker.decompress(daten, hoechstens + 1)
    except zlib.error:
        raise kein_bild() from None
    if len(text) > hoechstens:
        raise zu_gross()
    return text
