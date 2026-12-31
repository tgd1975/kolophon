"""Kleine, künstliche Bilddateien aus Bytes. Nur Köpfe und Metadaten, kein echtes Foto."""
import struct
import zlib

XMP_KOPF = b"http://ns.adobe.com/xap/1.0/\x00"
XMP_MEHR = b"http://ns.adobe.com/xmp/extension/\x00"


def xmp(inhalt: str) -> str:
    return (
        '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF><rdf:Description '
        f'xmlns:exif="http://ns.adobe.com/exif/1.0/" {inhalt}/></rdf:RDF></x:xmpmeta>'
    )


def tiff(ordnung="<", *, gps=None, exif_gps=None, ifd1_gps=None, miniatur=None, ausrichtung=True,
         xmp700=None) -> bytes:
    """Ein EXIF-Block. `gps`: Liste der Tags im GPS-Verzeichnis, `exif_gps` dasselbe unter dem
    Exif-Verzeichnis, `miniatur`: JPEG in IFD1, `xmp700`: XMP im Tag 700."""
    marke = b"II" if ordnung == "<" else b"MM"
    kopf = marke + struct.pack(ordnung + "HI", 42, 8)
    daten = bytearray(kopf)

    def verzeichnis(eintraege, naechstes=0):
        start = len(daten)
        daten.extend(struct.pack(ordnung + "H", len(eintraege)))
        for tag, typ, anzahl, wert in eintraege:
            daten.extend(struct.pack(ordnung + "HHII", tag, typ, anzahl, wert))
        daten.extend(struct.pack(ordnung + "I", naechstes))
        return start

    def setze(stelle, wert):
        daten[stelle:stelle + 4] = struct.pack(ordnung + "I", wert)

    ifd0 = [(0x0112, 3, 1, 1)] if ausrichtung else []
    if gps is not None:
        ifd0.append((0x8825, 4, 1, 0))
    if exif_gps is not None:
        ifd0.append((0x8769, 4, 1, 0))
    if xmp700 is not None:
        ifd0.append((700, 1, len(xmp700), 0))
    start = verzeichnis(ifd0)

    def wertfeld(tag):
        return start + 2 + 12 * [eintrag[0] for eintrag in ifd0].index(tag) + 8

    if gps is not None:
        setze(wertfeld(0x8825), verzeichnis([(tag, 2, 2, 0) for tag in gps]))
    if exif_gps is not None:
        unter = verzeichnis([(0x8825, 4, 1, 0)])
        setze(wertfeld(0x8769), unter)
        setze(unter + 2 + 8, verzeichnis([(tag, 2, 2, 0) for tag in exif_gps]))
    if xmp700 is not None:
        setze(wertfeld(700), len(daten))
        daten.extend(xmp700)
    if ifd1_gps is not None or miniatur is not None:
        ifd1 = []
        if ifd1_gps is not None:
            ifd1.append((0x8825, 4, 1, 0))
        if miniatur is not None:
            ifd1 += [(0x0201, 4, 1, 0), (0x0202, 4, 1, len(miniatur))]
        zweites = verzeichnis(ifd1)
        setze(start + 2 + 12 * len(ifd0), zweites)
        stelle = 0
        if ifd1_gps is not None:
            setze(zweites + 2 + 8, verzeichnis([(tag, 2, 2, 0) for tag in ifd1_gps]))
            stelle = 1
        if miniatur is not None:
            setze(zweites + 2 + 12 * stelle + 8, len(daten))
            daten.extend(miniatur)
    return bytes(daten)


def segment(marke: int, inhalt: bytes) -> bytes:
    return bytes([0xFF, marke]) + struct.pack(">H", len(inhalt) + 2) + inhalt


def jpeg(breite=40, hoehe=30, *, exif=None, app1=(), anhang=b"", fuellung=b"", spaet=(),
         segmente=()) -> bytes:
    """`segmente`: weitere Abschnitte als (Marke, Inhalt)."""
    teile = [b"\xff\xd8", segment(0xE0, b"JFIF\x00\x01\x02\x00\x00\x01\x00\x01\x00\x00")]
    if exif is not None:
        teile.append(segment(0xE1, b"Exif\x00\x00" + exif))
    teile += [segment(0xE1, inhalt) for inhalt in app1]
    teile += [segment(marke, inhalt) for marke, inhalt in segmente]
    teile.append(segment(0xC0, struct.pack(">BHHB", 8, hoehe, breite, 1) + b"\x01\x11\x00"))
    teile.append(segment(0xDA, b"\x01\x01\x00\x00\x3f\x00") + b"\x12\xff\x00\x34\xff\xd0\x56" + fuellung)
    teile += [segment(0xE1, inhalt) for inhalt in spaet]
    teile += [b"\xff\xd9", anhang]
    return b"".join(teile)


def chunk(typ: bytes, inhalt: bytes) -> bytes:
    return struct.pack(">I", len(inhalt)) + typ + inhalt + struct.pack(">I", zlib.crc32(typ + inhalt))


def png(breite=40, hoehe=30, *, zusatz=()) -> bytes:
    kopf = struct.pack(">IIBBBBB", breite, hoehe, 8, 0, 0, 0, 0)
    teile = [b"\x89PNG\r\n\x1a\n", chunk(b"IHDR", kopf)]
    teile += [chunk(typ, inhalt) for typ, inhalt in zusatz]
    teile += [chunk(b"IDAT", zlib.compress(b"\x00" * 8)), chunk(b"IEND", b"")]
    return b"".join(teile)


def riff(typ: bytes, inhalt: bytes) -> bytes:
    return typ + struct.pack("<I", len(inhalt)) + inhalt + b"\x00" * (len(inhalt) % 2)


def webp(breite=40, hoehe=30, *, form="VP8L", zusatz=()) -> bytes:
    if form == "VP8L":
        bild = riff(b"VP8L", b"\x2f" + struct.pack("<I", (breite - 1) | ((hoehe - 1) << 14)))
    else:
        bild = riff(b"VP8 ", b"\x10\x00\x00\x9d\x01\x2a" + struct.pack("<HH", breite, hoehe))
    teile = []
    if form == "VP8X":
        masse = (breite - 1).to_bytes(3, "little") + (hoehe - 1).to_bytes(3, "little")
        teile.append(riff(b"VP8X", b"\x00\x00\x00\x00" + masse))
    teile += [bild] + [riff(typ, inhalt) for typ, inhalt in zusatz]
    koerper = b"WEBP" + b"".join(teile)
    return b"RIFF" + struct.pack("<I", len(koerper)) + koerper


def iim(*datensaetze) -> bytes:
    """IPTC: (Reihe, Nummer, Inhalt) je Datensatz."""
    return b"".join(b"\x1c" + struct.pack(">BBH", reihe, nummer, len(inhalt)) + inhalt
                    for reihe, nummer, inhalt in datensaetze)


def irb(*ressourcen) -> bytes:
    """Photoshop-Ressourcen: (Kennung, Inhalt)."""
    return b"".join(b"8BIM" + struct.pack(">H", kennung) + b"\x00\x00"
                    + struct.pack(">I", len(inhalt)) + inhalt + b"\x00" * (len(inhalt) % 2)
                    for kennung, inhalt in ressourcen)


def app13(*ressourcen) -> tuple[int, bytes]:
    return 0xED, b"Photoshop 3.0\x00" + irb(*ressourcen)


def rohprofil(name: str, inhalt: bytes) -> bytes:
    """Wie ImageMagick ein Profil in einen PNG-Text legt."""
    ziffern = inhalt.hex().encode()
    zeilen = b"\n".join(ziffern[i:i + 72] for i in range(0, len(ziffern), 72))
    return b"\n%s\n%8d\n%s\n" % (name.encode(), len(inhalt), zeilen)
