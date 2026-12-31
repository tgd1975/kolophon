"""Ortsdaten in EXIF (TIFF-Aufbau) und XMP. Was sich nicht lesen lässt, gilt als verdächtig."""
import re
import struct

from .fehler import Bildfehler, ort

_GPS_VERZEICHNIS = 0x8825
_EXIF_VERZEICHNIS = 0x8769
_XMP_TAG = 700
_MINIATUR = 0x0201
_MINIATUR_LAENGE = 0x0202
_HOECHSTENS_VERZEICHNISSE = 16
_HOECHSTENS_EINTRAEGE = 1000

_XMP_ORT = re.compile(
    rb"GPS(?:Latitude|Longitude|Altitude|Dest|Img|MapDatum|Position|AreaInformation|Track|Speed"
    rb"|DateStamp|TimeStamp|DateTime|HPositioningError|Coordinates)"
    rb"|[:<](?:City|Country|CountryCode|CountryName|State|ProvinceState|Sublocation|Location"
    rb"|LocationCreated|LocationShown)(?![A-Za-z])"
)


def pruefe_xmp(daten: bytes) -> None:
    # Ohne Nullbytes ist auch UTF-16 und UTF-32 als ASCII lesbar
    if _XMP_ORT.search(daten.replace(b"\x00", b"")):
        raise ort()


def pruefe_exif(daten: bytes, pruefe_miniatur) -> None:
    """`daten`: ab dem TIFF-Kopf. `pruefe_miniatur(bytes)` prüft ein eingebettetes JPEG."""
    try:
        _verzeichnisse(daten, pruefe_miniatur)
    except (struct.error, IndexError, ValueError):
        raise ort() from None


def _verzeichnisse(daten: bytes, pruefe_miniatur) -> None:
    ordnung = {b"II": "<", b"MM": ">"}.get(daten[:2])
    if ordnung is None:
        raise ValueError("kein TIFF")
    zahl, erstes = struct.unpack_from(ordnung + "HI", daten, 2)
    if zahl != 42:
        raise ValueError("kein TIFF")
    offen, gesehen = [erstes], set()
    while offen:
        start = offen.pop()
        if start == 0 or start in gesehen:
            continue
        gesehen.add(start)
        if len(gesehen) > _HOECHSTENS_VERZEICHNISSE:
            raise ValueError("zu viele Verzeichnisse")
        eintraege, anzahlen, naechstes = _eintraege(daten, ordnung, start)
        offen.append(naechstes)
        for tag, wert in eintraege.items():
            if tag == _XMP_TAG:
                _pruefe_xmp_tag(daten, wert, anzahlen[tag])
            elif tag == _GPS_VERZEICHNIS:
                # Tag 0 ist nur die Versionsnummer
                if any(t != 0 for t in _eintraege(daten, ordnung, wert)[0]):
                    raise ort()
            elif tag == _EXIF_VERZEICHNIS:
                offen.append(wert)
        if _MINIATUR in eintraege and _MINIATUR_LAENGE in eintraege:
            anfang, laenge = eintraege[_MINIATUR], eintraege[_MINIATUR_LAENGE]
            if anfang + laenge > len(daten):
                raise ValueError("Miniatur liegt außerhalb")
            try:
                pruefe_miniatur(daten[anfang : anfang + laenge])
            except Bildfehler as fehler:
                if fehler.code == "ortsdaten_enthalten":
                    raise


def _pruefe_xmp_tag(daten: bytes, stelle: int, laenge: int) -> None:
    """XMP steht dort als Bytes: Die Anzahl ist die Länge, der Wert die Stelle im Block."""
    if laenge <= 4:
        return  # passt ins Feld selbst und ist zu kurz für eine Angabe
    if stelle + laenge > len(daten):
        raise ValueError("XMP liegt außerhalb")
    pruefe_xmp(daten[stelle : stelle + laenge])


def _eintraege(daten: bytes, ordnung: str, start: int) -> tuple[dict, dict, int]:
    """Wert und Anzahl je Tag, dazu die Stelle des nächsten Verzeichnisses."""
    (anzahl,) = struct.unpack_from(ordnung + "H", daten, start)
    if anzahl > _HOECHSTENS_EINTRAEGE:
        raise ValueError("zu viele Einträge")
    eintraege, anzahlen = {}, {}
    for nummer in range(anzahl):
        stelle = start + 2 + 12 * nummer
        tag, typ, anzahlen[tag] = struct.unpack_from(ordnung + "HHI", daten, stelle)
        # SHORT steht linksbündig im Feld, sonst zählt das ganze Feld
        form = ordnung + ("H" if typ == 3 else "I")
        (eintraege[tag],) = struct.unpack_from(form, daten, stelle + 8)
    ende = start + 2 + 12 * anzahl
    naechstes = struct.unpack_from(ordnung + "I", daten, ende)[0] if ende + 4 <= len(daten) else 0
    return eintraege, anzahlen, naechstes
