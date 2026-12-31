"""Erzeugt künstliche Regalbilder mit bekannter Wahrheit für den Testkasten.

Je Boden entsteht ein breiter Streifen Buchrücken, aus dem überlappende Bilder geschnitten werden, wie beim
Abfotografieren eines Kastens. Gleicher Startwert ergibt gleiche Bilder. Die Bilder haben keine Metadaten
und gehören nie ins Repository.

Aufruf: python -m kolophon_lokal.regalbilder <Zielordner> [--startwert 1]
"""
import argparse
import json
import os
import random
from dataclasses import asdict, dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .buchtexte import BUECHER

# DejaVu ist frei lizenziert, kann Kyrillisch und kommt vom System (Paket fonts-dejavu-core).
SCHRIFT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BILD_BREITE, BILD_HOEHE = 1200, 800
SCHRITT = 800  # Abstand zweier Aufnahmen; 400 Pixel überlappen
BODENKANTE = 760
RESTBREITE = 20  # schmälere Anschnitte erkennt niemand; sie stehen als Rest in der Wahrheit
HINTERGRUND = (188, 178, 164)
FARBEN = [(122, 46, 46), (36, 74, 112), (45, 96, 66), (196, 164, 92), (94, 60, 110), (210, 205, 190),
          (40, 40, 44), (168, 92, 48), (70, 110, 120), (225, 214, 170)]


class SchriftFehlt(Exception):
    pass


@dataclass(frozen=True)
class Ruecken:
    """Ein sichtbarer Buchrücken in einem Bild. `exemplar` zählt das Buch im Regal, nicht den Titel.

    `rest` kennzeichnet Streifen unter RESTBREITE am Bildrand: Die Auswertung zählt sie weder als gefunden
    noch als übersehen.
    """

    exemplar: int
    titel: str | None
    autor: str | None
    sprache: str | None
    lesbar: bool
    angeschnitten: bool
    rahmen: tuple  # (links, oben, rechts, unten) in Pixeln des Bildes, rechts und unten ausschließlich
    rest: bool = False


@dataclass
class Bild:
    name: str
    boden: int
    bild: Image.Image
    ruecken: list


@dataclass
class Kasten:
    startwert: int
    bilder: list

    def speichere(self, ziel):
        """Schreibt die Bilder als JPEG ohne Metadaten und die Wahrheit als wahrheit.json."""
        ziel = Path(ziel)
        ziel.mkdir(parents=True, exist_ok=True)
        pfade, wahrheit = [], []
        for b in self.bilder:
            pfade.append(ziel / f"{b.name}.jpg")
            b.bild.save(pfade[-1], quality=90)
            wahrheit.append({"name": b.name, "boden": b.boden, "ruecken": [asdict(r) for r in b.ruecken]})
        (ziel / "wahrheit.json").write_text(
            json.dumps({"startwert": self.startwert, "bilder": wahrheit}, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        return pfade


@dataclass
class _Stand:
    """Ein Rücken an seinem Platz im Streifen."""

    exemplar: int
    titel: str
    autor: str
    sprache: str
    farbe: tuple
    breite: int
    hoehe: int
    links: int = 0
    lesbar: bool = True


def _schrift(groesse):
    datei = os.environ.get("KOLOPHON_SCHRIFT", SCHRIFT)
    try:
        return ImageFont.truetype(datei, groesse, layout_engine=ImageFont.Layout.BASIC)
    except OSError as fehler:
        raise SchriftFehlt(f"Schrift {datei} fehlt. 'sudo apt install fonts-dejavu-core' "
                           "oder KOLOPHON_SCHRIFT auf eine Schrift mit Kyrillisch setzen.") from fehler


def _buecher(zufall):
    """Reihum durch alle Sprachen, damit jeder Boden gemischt ist."""
    stapel = {sprache: zufall.sample(liste, len(liste)) for sprache, liste in BUECHER.items()}
    band = 1
    while True:
        for i in range(len(next(iter(BUECHER.values())))):
            for sprache in zufall.sample(sorted(stapel), len(stapel)):
                titel, autor = stapel[sprache][i]
                yield (titel if band == 1 else f"{titel} {band}"), autor, sprache
        band += 1


def _neuer_stand(zufall, buecher, exemplar, hoechstbreite=130):
    titel, autor, sprache = next(buecher)
    return _Stand(exemplar, titel, autor, sprache, zufall.choice(FARBEN),
                  zufall.randint(70, hoechstbreite), zufall.randint(540, 700))


def _boden(zufall, buecher, nummer, erstes_exemplar, breite):
    staende, links, exemplar = [], 6, erstes_exemplar
    paar_offen, unlesbar_offen = nummer == 1, nummer == 2
    while True:
        if paar_offen and links >= SCHRITT + 20:  # liegt ganz im Überlapp der ersten beiden Bilder
            erstes = _neuer_stand(zufall, buecher, exemplar, hoechstbreite=100)
            neu = [erstes, _Stand(**{**asdict(erstes), "exemplar": exemplar + 1})]
            paar_offen = False
        else:
            neu = [_neuer_stand(zufall, buecher, exemplar)]
        for stand in neu:
            if links + stand.breite > breite - 6:
                return staende
            if unlesbar_offen and links >= BILD_BREITE + 100:
                stand.lesbar, unlesbar_offen = False, False
            stand.links = links
            staende.append(stand)
            links += stand.breite + zufall.randint(1, 3)
            exemplar += 1


def _male_ruecken(streifen, stand):
    hell = sum(f * g for f, g in zip(stand.farbe, (0.299, 0.587, 0.114))) > 140
    schriftfarbe = (30, 28, 26) if hell else (242, 238, 225)
    # Waagrecht zeichnen, dann aufstellen: Länge = Höhe des Rückens.
    flaeche = Image.new("RGB", (stand.hoehe, stand.breite), stand.farbe)
    stift = ImageDraw.Draw(flaeche)
    for x in (14, stand.hoehe - 18):
        stift.rectangle((x, 0, x + 3, stand.breite), fill=schriftfarbe if stand.lesbar else stand.farbe)
    text = f"{stand.autor}  ·  {stand.titel}"
    groesse = min(34, int(stand.breite * 0.36))
    while groesse > 12 and stift.textlength(text, font=_schrift(groesse)) > stand.hoehe - 70:
        groesse -= 1
    if not stand.lesbar:  # abgegriffen: kaum Kontrast und verwischt
        schriftfarbe = tuple((3 * f + s) // 4 for f, s in zip(stand.farbe, schriftfarbe))
    stift.text((stand.hoehe / 2, stand.breite / 2), text, font=_schrift(groesse), fill=schriftfarbe, anchor="mm")
    if not stand.lesbar:
        flaeche = flaeche.filter(ImageFilter.GaussianBlur(9))
    # Englisch und Spanisch laufen von oben nach unten, die anderen von unten nach oben.
    drehung = Image.Transpose.ROTATE_270 if stand.sprache in ("en", "es") else Image.Transpose.ROTATE_90
    streifen.paste(flaeche.transpose(drehung), (stand.links, BODENKANTE - stand.hoehe))


def _sichtbar(stand, von):
    links, rechts = max(stand.links - von, 0), min(stand.links + stand.breite - von, BILD_BREITE)
    if rechts <= links:
        return None
    rest = rechts - links < RESTBREITE
    lesbar = stand.lesbar and not rest
    return Ruecken(
        exemplar=stand.exemplar,
        titel=stand.titel if lesbar else None,
        autor=stand.autor if lesbar else None,
        sprache=stand.sprache if lesbar else None,
        lesbar=lesbar,
        angeschnitten=stand.links <= von or stand.links + stand.breite >= von + BILD_BREITE,
        rahmen=(links, BODENKANTE - stand.hoehe, rechts, BODENKANTE),
        rest=rest,
    )


def erzeuge_kasten(startwert, boeden=2, bilder_je_boden=3):
    zufall = random.Random(startwert)
    buecher = _buecher(zufall)
    breite = BILD_BREITE + (bilder_je_boden - 1) * SCHRITT
    bilder, exemplar = [], 1
    for boden in range(1, boeden + 1):
        streifen = Image.new("RGB", (breite, BILD_HOEHE), HINTERGRUND)
        ImageDraw.Draw(streifen).rectangle((0, BODENKANTE, breite, BILD_HOEHE), fill=(104, 74, 50))
        staende = _boden(zufall, buecher, boden, exemplar, breite)
        for stand in staende:
            _male_ruecken(streifen, stand)
        exemplar += len(staende)
        for nummer in range(bilder_je_boden):
            von = nummer * SCHRITT
            bilder.append(Bild(
                name=f"boden{boden}_bild{nummer + 1}", boden=boden,
                bild=streifen.crop((von, 0, von + BILD_BREITE, BILD_HOEHE)),
                ruecken=[r for stand in staende if (r := _sichtbar(stand, von))],
            ))
    return Kasten(startwert, bilder)


def lade_kasten(ordner: Path) -> list[dict]:
    """Die Bilder eines gespeicherten Testkastens: name, boden, ruecken (die Wahrheit) und inhalt."""
    ordner = Path(ordner)
    wahrheit = json.loads((ordner / "wahrheit.json").read_text(encoding="utf-8"))
    return [{**b, "inhalt": (ordner / f"{b['name']}.jpg").read_bytes()} for b in wahrheit["bilder"]]


def bewegung(kasten: list[dict], platz: int) -> dict | None:
    """Wie das Handy beim Abfahren: seitwärts, zum nächsten Boden hinunter und zurück."""
    if platz == 0:
        return None
    if kasten[platz]["boden"] != kasten[platz - 1]["boden"]:
        return {"x": -1.33, "y": 1.0}
    return {"x": 0.67, "y": 0.0}


def main():
    parser = argparse.ArgumentParser(prog="python -m kolophon_lokal.regalbilder")
    parser.add_argument("ziel", type=Path)
    parser.add_argument("--startwert", type=int, default=1)
    args = parser.parse_args()
    pfade = erzeuge_kasten(args.startwert).speichere(args.ziel)
    print(f"{len(pfade)} Bilder in {args.ziel}")


if __name__ == "__main__":
    main()
