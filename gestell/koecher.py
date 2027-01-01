# /// script
# requires-python = ">=3.11"
# dependencies = ["trimesh", "manifold3d", "numpy", "networkx", "scipy"]
# ///
"""Köcher für die StreamCam im Scan-Karton. Maße in mm: x ab der Kamerawand, y Breite (Mitte 0), z ab dem Falz unten.

Kamera, an der echten StreamCam gemessen: hinten 42 × 42 mm und 33 mm lang, am Ende 40,5; von dort in 29 mm auf 48 × 58 mm.
Auf den Seiten des hinteren Teils sitzt mittig je ein Nubbel, 5 × 10 mm und 1,6 mm hoch, längs zur Kamera.
"""

import json
from pathlib import Path
import numpy as np, trimesh

ACHSE, LINSE = 40.0, 92.0  # Mitte des Spalts; Vorderkante der Kamera 120 mm unter dem Buch
HINTEN, HOCH, BREIT = 42.0, 48.0, 58.0  # hinterer Teil im Quadrat; vorn x und y
LANG, KONUS = 33.0, 29.0  # hinterer Teil, dann die Verbreiterung bis zur Linse
NUBBEL, NUBBEL_BREIT, NUBBEL_LANG = 1.6, 5.0, 10.0
LUFT, WAND, BODEN = 0.75, 3.25, 4.0  # Luft rundum
RINNE = 8.0  # Breite der Rinnen für die Nubbel, in der Mitte jeder Seite über die ganze Höhe
KABEL = 16.0  # Schlitz: am Kabel sitzt ein Ring mit rund 13,5 mm
Z0 = LINSE - KONUS - LANG  # hier steht die Kamera auf
UNTEN, OBEN, KOERPER_OBEN = Z0 - BODEN, 80.0, Z0 + LANG - 1  # Flügel bis OBEN, der Köcher selbst bis unter die Naht
VERSTELLEN, SCHRAUBE = 30.0, 3.4  # M3
LOCH = 40.75  # 1 Langloch je Seite, ab der Mitte
REIHEN = 20.0  # Abstand der zwei Schrauben in jedem Langloch, für je einen Gegenstreifen oben und unten
FLUEGEL = LOCH + 10  # halbe Breite der Rückenplatte
RUECKWAND = 0.0


def kiste(x0, x1, y0, y1, z0, z1):
    b = trimesh.creation.box([x1 - x0, y1 - y0, z1 - z0])
    b.apply_translation([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
    return b


def quader(x, y, z0, z1):  # mittig um die Achse der Kamera
    return kiste(ACHSE - x / 2, ACHSE + x / 2, -y / 2, y / 2, z0, z1)


def kamera():
    vorn = quader(HINTEN, HINTEN, Z0 + LANG, LINSE)
    oben = vorn.vertices[:, 2] > LINSE - 1
    vorn.vertices[oben] = (vorn.vertices[oben] - [ACHSE, 0, 0]) * [HOCH / HINTEN, BREIT / HINTEN, 1] + [ACHSE, 0, 0]
    z = Z0 + LANG / 2
    nubbel = [
        quader(x, y, z - NUBBEL_LANG / 2, z + NUBBEL_LANG / 2)
        for x, y in ((HINTEN + 2 * NUBBEL, NUBBEL_BREIT), (NUBBEL_BREIT, HINTEN + 2 * NUBBEL))
    ]
    return trimesh.boolean.union([quader(HINTEN, HINTEN, Z0, Z0 + LANG), vorn, *nubbel])


b = HINTEN / 2 + LUFT + WAND
mitte = (UNTEN + OBEN) / 2
innen, rinne = HINTEN + 2 * LUFT, HINTEN + 2 * (NUBBEL + LUFT)
teile = [
    quader(2 * b, 2 * b, UNTEN, KOERPER_OBEN),
    *[
        kiste(RUECKWAND, RUECKWAND + 4, min(s * (b - 8), s * FLUEGEL), max(s * (b - 8), s * FLUEGEL), UNTEN, OBEN)
        for s in (-1, 1)
    ],  # dazwischen frei: spart Druckzeit
    *[kiste(RUECKWAND + 3, ACHSE - b + 1, s * (b - 6) - 2, s * (b - 6) + 2, UNTEN, KOERPER_OBEN) for s in (-1, 1)],
]
weg = [
    quader(innen, innen, Z0, OBEN + 1),
    quader(rinne, RINNE, Z0, OBEN + 1),
    quader(RINNE, rinne, Z0, OBEN + 1),
    kiste(ACHSE - KABEL / 2, ACHSE + b + 1, -KABEL / 2, KABEL / 2, UNTEN - 1, OBEN + 1),
]
for y in (-LOCH, LOCH):
    l = VERSTELLEN / 2
    weg.append(kiste(RUECKWAND - 1, RUECKWAND + 5, y - SCHRAUBE / 2, y + SCHRAUBE / 2, mitte - l, mitte + l))
    for z in (mitte - l, mitte + l):
        c = trimesh.creation.cylinder(radius=SCHRAUBE / 2, height=6, sections=40)
        c.apply_transform(trimesh.geometry.align_vectors([0, 0, 1], [1, 0, 0]))
        c.apply_translation([RUECKWAND + 2, y, z])
        weg.append(c)
k = trimesh.boolean.difference([trimesh.boolean.union(teile), *weg])
assert k.is_watertight and len(k.split()) == 1
kam = kamera()
assert kam.is_watertight
assert trimesh.boolean.intersection([k, kam]).volume < 0.01, "Kamera stößt an"
for dz in (5, 20, 50):  # von oben einsetzen
    kk = kam.copy()
    kk.apply_translation([0, 0, dz])
    assert trimesh.boolean.intersection([k, kk]).volume < 0.01, f"klemmt bei {dz}"
d = Path(__file__).parent
# daraus entstehen Gegenstreifen, Abstandshalter und Zeichnung
json.dump(
    dict(
        loch_y=[-LOCH, LOCH],
        loch_z=[mitte - REIHEN / 2, mitte + REIHEN / 2],
        unten=UNTEN,
        oben=OBEN,
        koerper_oben=KOERPER_OBEN,
        breit=2 * FLUEGEL,
        koerper_y=b,
        koerper_x=[ACHSE - b, ACHSE + b],
    ),
    open(d / "koecher.json", "w"),
)
k.apply_translation([0, 0, -UNTEN])
k.export(d / "stl/koecher.stl")
print(
    "Köcher",
    np.round(k.extents, 1),
    f"{k.volume / 1000 * 1.24:.0f} g (voll); Schrauben z = {mitte - REIHEN / 2:.1f} und {mitte + REIHEN / 2:.1f} über dem Falz, y ±{LOCH:.2f}, Höhe ±{(VERSTELLEN - REIHEN) / 2:.0f} verstellbar; Unterkante z = {UNTEN:.1f}",
)
