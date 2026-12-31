"""Ortsdaten im IPTC-Block, wie ihn Bildprogramme in JPEG (APP13) und PNG ablegen."""
from .fehler import Bildfehler, ort
from .orte import pruefe_exif, pruefe_xmp

PHOTOSHOP = b"Photoshop 3.0\x00"
_SIGNATUREN = (b"8BIM", b"MeSa", b"AgHg", b"PHUT", b"DCSR")
_IPTC, _EXIF, _XMP, _MINIATUREN = 0x0404, 0x0422, 0x0424, (0x0409, 0x040C)
_MINIATUR_KOPF = 28
# Datensätze der Reihe 2: Code und Name des gezeigten Orts, Stadt, Ortsteil, Region, Land
_ORT = frozenset({26, 27, 90, 92, 95, 100, 101})


def pruefe_iptc(daten: bytes, pruefe_miniatur) -> None:
    """Photoshop-Ressourcen oder reine IPTC-Datensätze. Unlesbares gilt als verdächtig."""
    daten = daten.removeprefix(PHOTOSHOP)
    if daten.startswith(_SIGNATUREN):
        _ressourcen(daten, pruefe_miniatur)
    else:
        _datensaetze(daten)


def _ressourcen(daten: bytes, pruefe_miniatur) -> None:
    stelle = 0
    while daten[stelle : stelle + 4] in _SIGNATUREN:
        if stelle + 7 > len(daten):
            raise ort()
        kennung = int.from_bytes(daten[stelle + 4 : stelle + 6], "big")
        name = 1 + daten[stelle + 6]  # Länge und Zeichen, auf gerade aufgefüllt
        anfang = stelle + 6 + name + name % 2
        laenge = int.from_bytes(daten[anfang : anfang + 4], "big")
        inhalt = daten[anfang + 4 : anfang + 4 + laenge]
        if anfang + 4 > len(daten) or len(inhalt) != laenge:
            raise ort()
        stelle = anfang + 4 + laenge + laenge % 2
        if kennung == _IPTC:
            _datensaetze(inhalt)
        elif kennung == _EXIF:
            pruefe_exif(inhalt, pruefe_miniatur)
        elif kennung == _XMP:
            pruefe_xmp(inhalt)
        elif kennung in _MINIATUREN:
            _pruefe_vorschau(inhalt[_MINIATUR_KOPF:], pruefe_miniatur)
    if any(daten[stelle:]):
        raise ort()


def _pruefe_vorschau(daten: bytes, pruefe_miniatur) -> None:
    try:
        pruefe_miniatur(daten)
    except Bildfehler as fehler:
        if fehler.code == "ortsdaten_enthalten":
            raise


def _datensaetze(daten: bytes) -> None:
    stelle = 0
    while daten[stelle : stelle + 1] == b"\x1c":
        if stelle + 5 > len(daten):
            raise ort()
        reihe, nummer = daten[stelle + 1], daten[stelle + 2]
        laenge = int.from_bytes(daten[stelle + 3 : stelle + 5], "big")
        stelle += 5
        if laenge & 0x8000:  # lange Form: so viele Bytes nennen die Länge
            stellen = laenge & 0x7FFF
            if not 1 <= stellen <= 4 or stelle + stellen > len(daten):
                raise ort()
            laenge = int.from_bytes(daten[stelle : stelle + stellen], "big")
            stelle += stellen
        if stelle + laenge > len(daten) or (reihe == 2 and nummer in _ORT):
            raise ort()
        stelle += laenge
    if any(daten[stelle:]):
        raise ort()
