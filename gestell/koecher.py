# /// script
# requires-python = ">=3.11"
# dependencies = ["trimesh", "manifold3d", "shapely", "numpy", "mapbox-earcut", "networkx", "scipy"]
# ///
"""Köcher für die StreamCam im Scan-Karton. Maße in mm: x ab der Kamerawand, y Breite (Mitte 0), z ab dem Falz unten.

Kamera: 58 × 48 mm vorn und 66 mm lang laut Logitech; Verjüngung, Knickschutz und Knopf aus Logitechs Seitenansicht
gemessen (48 mm = 295 Bildpunkte), auf etwa 1 mm genau.
"""

import json
from pathlib import Path
import numpy as np, trimesh
from shapely.geometry import Polygon

ACHSE, LINSE = 40.0, 92.0  # Mitte des Spalts; Vorderkante der Kamera 120 mm unter dem Buch
BREIT, HOCH, HINTEN = 58.0, 48.0, 42.0  # vorn breit × hoch, hoch hinter der Naht
KOERPER, KONUS = 60.9, 28.5  # Länge ohne Knickschutz; so weit reicht die Verjüngung von vorn
LUFT_X, LUFT_Y, WAND, BODEN = 1.5, 0.75, 2.0, 4.0  # Knopf steht 1 mm vor, deshalb mehr Luft in x
KABEL = 11.0  # Schlitz: Knickschutz 8,6 mm
Z0 = LINSE - KOERPER  # hier steht die Kamera auf
UNTEN, OBEN = Z0 - BODEN, 79.0
FLUEGEL, VERSTELLEN, SCHRAUBE = 39.0, 30.0, 4.3
LOCH = (9.0, 29.0)  # 2 Langlöcher je Seite, ab der Köcherwand
RUECKWAND = 0.0


def kiste(x0, x1, y0, y1, z0, z1):
    b = trimesh.creation.box([x1 - x0, y1 - y0, z1 - z0])
    b.apply_translation([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
    return b


def prisma(punkte, breite):  # Profil in x, z über die Breite gezogen
    p = trimesh.creation.extrude_polygon(Polygon(punkte), breite)
    p.apply_transform(np.array([[1, 0, 0, 0], [0, 0, -1, breite / 2], [0, 1, 0, 0], [0, 0, 0, 1.0]]))
    return p


def koerper(lx=0.0, ly=0.0, oben=LINSE):
    h, v = HINTEN / 2 + lx, HOCH / 2 + lx
    zk = LINSE - KONUS
    vo = h + (v - h) * (oben - zk) / KONUS
    return prisma(
        [(ACHSE - h, Z0), (ACHSE + h, Z0), (ACHSE + h, zk), (ACHSE + vo, oben), (ACHSE - vo, oben), (ACHSE - h, zk)],
        BREIT + 2 * ly,
    )


r, b = HOCH / 2 + LUFT_X + WAND, BREIT / 2 + LUFT_Y + WAND
mitte = (UNTEN + OBEN) / 2
teile = [
    kiste(ACHSE - r, ACHSE + r, -b, b, UNTEN, OBEN),
    *[
        kiste(
            RUECKWAND,
            RUECKWAND + 4,
            min(s * (b - 8), s * (b + FLUEGEL)),
            max(s * (b - 8), s * (b + FLUEGEL)),
            UNTEN,
            OBEN,
        )
        for s in (-1, 1)
    ],  # dazwischen frei: spart Druckzeit
    *[kiste(RUECKWAND + 3, ACHSE - r + 1, s * (b - 6) - 2, s * (b - 6) + 2, UNTEN, OBEN) for s in (-1, 1)],
]
weg = [
    koerper(LUFT_X, LUFT_Y, OBEN + 1),
    kiste(ACHSE - KABEL / 2, ACHSE + r + 1, -KABEL / 2, KABEL / 2, UNTEN - 1, OBEN + 1),
]
for s, a in [(s, a) for s in (-1, 1) for a in LOCH]:
    y = s * (b + a)
    l = VERSTELLEN / 2
    weg.append(kiste(RUECKWAND - 1, RUECKWAND + 5, y - SCHRAUBE / 2, y + SCHRAUBE / 2, mitte - l, mitte + l))
    for z in (mitte - l, mitte + l):
        c = trimesh.creation.cylinder(radius=SCHRAUBE / 2, height=6, sections=40)
        c.apply_transform(trimesh.geometry.align_vectors([0, 0, 1], [1, 0, 0]))
        c.apply_translation([RUECKWAND + 2, y, z])
        weg.append(c)
k = trimesh.boolean.difference([trimesh.boolean.union(teile), *weg])
assert k.is_watertight and len(k.split()) == 1
kam = koerper()
assert trimesh.boolean.intersection([k, kam]).volume < 0.01, "Kamera stößt an"
for dz in (5, 20, 50):  # von oben einsetzen
    kk = kam.copy()
    kk.apply_translation([0, 0, dz])
    assert trimesh.boolean.intersection([k, kk]).volume < 0.01, f"klemmt bei {dz}"
d = Path(__file__).parent
# daraus entstehen Gegenstreifen, Abstandshalter und Zeichnung
json.dump(
    dict(
        loch_y=[s * (b + a) for s, a in ((-1, LOCH[1]), (-1, LOCH[0]), (1, LOCH[0]), (1, LOCH[1]))],
        loch_z=mitte,
        unten=UNTEN,
        oben=OBEN,
        breit=2 * (b + FLUEGEL),
        koerper_y=b,
        koerper_x=[ACHSE - r, ACHSE + r],
    ),
    open(d / "koecher.json", "w"),
)
k.apply_translation([0, 0, -UNTEN])
k.export(d / "stl/koecher.stl")
print(
    "Köcher",
    np.round(k.extents, 1),
    f"{k.volume / 1000 * 1.24:.0f} g (voll); Mitte Schrauben z = {mitte:.1f} über dem Falz, y ±{b + LOCH[0]:.2f} und ±{b + LOCH[1]:.2f}; Unterkante z = {UNTEN:.1f}",
)
