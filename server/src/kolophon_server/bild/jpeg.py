"""JPEG: Maße aus dem Kopf, Ortsdaten in allen Abschnitten und hinter dem Ende."""
import re

from .fehler import kein_bild, ort
from .orte import pruefe_exif, pruefe_xmp

_XMP_MEHR = b"http://ns.adobe.com/xmp/extension/\x00"
_MARKE_IM_STROM = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]")
_BILDKOPF = frozenset(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}
_OHNE_LAENGE = frozenset({0x01, 0xD8, *range(0xD0, 0xD8)})
# Standort in Filmen, die Handys an das Foto anhängen
_FILM_ORT = (b"\xa9xyz", b"com.apple.quicktime.location", b"com.android.capture.location")
_HOECHSTENS_WEITERE = 8


def masse(daten: bytes) -> tuple[int, int]:
    """Breite und Höhe. Ortsdaten werfen einen Fehler."""
    groesse, ende = _lies(daten, 0)
    _pruefe_anhang(daten, ende)
    return groesse


def _lies(daten: bytes, start: int, *, miniatur=False) -> tuple[tuple[int, int], int]:
    """Ein Bild ab `start`: seine Maße und die Stelle nach seinem Ende."""
    stelle, ende = start + 2, len(daten)
    breite = hoehe = 0
    strom = False
    stuecke: list[tuple[bytes, bytes]] = []
    while stelle + 1 < len(daten):
        if daten[stelle] != 0xFF:
            raise kein_bild()
        marke = daten[stelle + 1]
        if marke == 0xFF:  # Füllbyte
            stelle += 1
            continue
        if marke == 0xD9:
            ende = stelle + 2
            break
        if marke in _OHNE_LAENGE:
            stelle += 2
            continue
        laenge = int.from_bytes(daten[stelle + 2 : stelle + 4], "big")
        if laenge < 2 or stelle + 2 + laenge > len(daten):
            raise kein_bild()
        inhalt = daten[stelle + 4 : stelle + 2 + laenge]
        stelle += 2 + laenge
        if marke in _BILDKOPF:
            if len(inhalt) < 5:
                raise kein_bild()
            hoch = int.from_bytes(inhalt[1:3], "big")
            weit = int.from_bytes(inhalt[3:5], "big")
            if not hoch or not weit:
                raise kein_bild()
            breite, hoehe = max(breite, weit), max(hoehe, hoch)
        elif marke == 0xE1:
            _pruefe_app1(inhalt, stuecke, miniatur)
        elif marke == 0xDA:
            strom = True
            treffer = _MARKE_IM_STROM.search(daten, stelle)
            stelle = treffer.start() if treffer else len(daten)
    if stuecke:
        pruefe_xmp(b"".join(teil for _, teil in sorted(stuecke)))
    if not breite or not strom:
        raise kein_bild()
    return (breite, hoehe), ende


def _pruefe_app1(inhalt: bytes, stuecke: list, miniatur: bool) -> None:
    if inhalt.startswith(b"Exif\x00"):
        pruefe_exif(inhalt[6:], _zu_tief if miniatur else pruefe_miniatur)
        return
    pruefe_xmp(inhalt)
    if inhalt.startswith(_XMP_MEHR):
        # 32 Zeichen Kennung, 4 Byte Gesamtlänge, 4 Byte Versatz; ein Wort kann über die
        # Grenze zweier Stücke gehen
        rest = inhalt[len(_XMP_MEHR) :]
        stuecke.append((rest[:32] + rest[36:40], rest[40:]))


def pruefe_miniatur(daten: bytes) -> None:
    if daten.startswith(b"\xff\xd8\xff"):
        _lies(daten, 0, miniatur=True)


def _zu_tief(daten: bytes) -> None:
    # Eine Miniatur in der Miniatur kommt in keiner Kamera vor und wird nicht geprüft
    raise ort()


def _pruefe_anhang(daten: bytes, ab: int) -> None:
    anhang = daten[ab:]
    if not anhang:
        return
    if any(marke in anhang for marke in _FILM_ORT):
        raise ort()
    # Weitere Bilder hinter dem ersten, etwa Vorschau oder Helligkeitskarte
    stelle = daten.find(b"\xff\xd8\xff", ab)
    for _ in range(_HOECHSTENS_WEITERE):
        if stelle < 0:
            return
        try:
            _, weiter = _lies(daten, stelle)
        except Exception as fehler:
            if getattr(fehler, "code", None) == "ortsdaten_enthalten":
                raise
            weiter = stelle + 3
        stelle = daten.find(b"\xff\xd8\xff", weiter)
    if stelle >= 0:
        raise ort()  # mehr Bilder, als geprüft werden
