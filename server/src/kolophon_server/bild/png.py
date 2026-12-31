"""PNG: Maße aus IHDR, Ortsdaten in eXIf und in Textabschnitten."""
import re
import zlib

from .fehler import kein_bild, zu_gross
from .orte import pruefe_exif, pruefe_xmp

# Entpackt werden alle Texte eines Bildes zusammen höchstens so weit
_HOECHSTENS_TEXT = 1_000_000
_HEX = re.compile(rb"\s*[A-Za-z0-9 ]+\n\s*\d+\n([0-9a-fA-F\s]+)")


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
    if not pixeldaten:
        raise kein_bild()
    return groesse


def _pruefe_text(typ: bytes, inhalt: bytes, uebrig: int, pruefe_miniatur) -> int:
    """Prüft einen Textabschnitt und sagt, wie viele Zeichen er entpackt hat."""
    name, _, rest = inhalt.partition(b"\x00")
    entpackt = 0
    if typ == b"zTXt":
        rest = _entpacke(rest[1:], uebrig)
        entpackt = len(rest)
    elif typ == b"iTXt":
        gepackt = rest[:1] == b"\x01"
        rest = rest[2:].split(b"\x00", 2)[-1]  # Sprache und übersetzter Name
        if gepackt:
            rest = _entpacke(rest, uebrig)
            entpackt = len(rest)
    pruefe_xmp(name + b" " + rest)
    if name.startswith(b"Raw profile type") and (treffer := _HEX.match(rest)):
        ziffern = b"".join(treffer[1].split())
        profil = bytes.fromhex(ziffern[: len(ziffern) // 2 * 2].decode())
        if profil.startswith(b"Exif\x00"):
            pruefe_exif(profil[6:], pruefe_miniatur)
        else:
            pruefe_xmp(profil)
    return entpackt


def _entpacke(daten: bytes, hoechstens: int) -> bytes:
    entpacker = zlib.decompressobj()
    try:
        text = entpacker.decompress(daten, hoechstens + 1)
    except zlib.error:
        raise kein_bild() from None
    if len(text) > hoechstens:
        raise zu_gross()
    return text
