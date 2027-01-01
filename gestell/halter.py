# /// script
# requires-python = ">=3.11"
# dependencies = ["trimesh", "manifold3d", "shapely", "numpy", "mapbox-earcut", "networkx", "scipy"]
# ///
"""Lichthalter für den Scan-Karton, 1 Stück für die Leuchtleiste mit 10 LEDs. Maße in mm.

x ab der Innenseite der Kamerawand (Vorderwand bei 250), y ab der Mitte des Halters, z ab dem Falz unten.
Druck: auf der Rückenplatte liegend, ohne Stützen.
"""

import json, math, sys
from pathlib import Path
import numpy as np, trimesh
from shapely.geometry import Polygon

WAND, UK, FUSS, OK = 250.0, 10.0, 0.0, 74.0  # Innenseite Vorderwand; Platine ab UK; Halter vom Falz bis OK
NEIGUNG = 50.0  # LED-Achse gegen die Senkrechte
PB, PH = 90.0, 70.0  # Lochbrett 7 × 9 cm, quer eingebaut, unbeschnitten
REIHEN, R = 24, 2.54  # Lochreihen A bis X von der Wand weg, LEDs in der Mitte
KLEMM_REIHE = 18  # auf dieser Höhe klemmen 2 Schrauben M4 die Platine, unter der USB-C-Platine (bis Reihe J)
# Rippe neben der Platine, um STUFE höher als die Auflage: sicher unter der Dicke der Platine (1,2 bis 1,6 mm)
SCHULTER, STUFE, SPIEL = 7.0, 1.0, 0.5
PLATTE, RIPPE, FLUEGEL, LUFT = 3.0, 7.0, 20.0, 4.0  # LUFT: Platz für Lötstellen zwischen Platine und Rückenplatte
a = math.radians(NEIGUNG)
N = np.array([-math.sin(a), math.cos(a)])
AUF = np.array([math.cos(a), math.sin(a)])
OBEN = np.array([WAND - PLATTE - LUFT, UK + 1 + PH * AUF[1]])
UNTEN = OBEN - PH * AUF
MITTE = (OBEN + UNTEN) / 2
LED = MITTE + N * (1.6 + 4)
LOCH_Z, LOCH_Y, M_Y = (8.0, OK - 8), PB / 2 + FLUEGEL - 7, PB / 2 + SPIEL + 2.6

M = MITTE + AUF * ((REIHEN + 1) / 2 - KLEMM_REIHE) * R - N * 5


def kiste(x0, x1, y0, y1, z0, z1):
    b = trimesh.creation.box([x1 - x0, y1 - y0, z1 - z0])
    b.apply_translation([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2])
    return b


def prisma(p, y0, y1):
    k = trimesh.creation.extrude_polygon(Polygon(p), y1 - y0)
    k.apply_transform(np.array([[1, 0, 0, 0], [0, 0, -1, y1], [0, 1, 0, 0], [0, 0, 0, 1.0]]))
    return k


def zylinder(p, r, d, l):
    c = trimesh.creation.cylinder(radius=d / 2, height=l, sections=40)
    c.apply_transform(trimesh.geometry.align_vectors([0, 0, 1], r))
    c.apply_translation(p)
    return c


xi = WAND - PLATTE
P = lambda s, n: tuple(MITTE + AUF * s + N * n)
kante = -PH / 2 - SPIEL  # darunter die Leiste, auf der die Platine steht
rippe = [
    (xi + 1, FUSS),
    (P(kante - 2.5, 0)[0], FUSS),
    P(kante - 2.5, 0),
    P(kante - 2.5, STUFE),
    P(kante, STUFE),
    P(kante, 0),
    tuple(OBEN),
    (xi + 1, OBEN[1]),
]
schulter = [
    (xi + 1, FUSS),
    (P(kante - 2.5, 0)[0], FUSS),
    P(kante - 2.5, 0),
    P(kante - 2.5, STUFE),
    P(PH / 2, STUFE),
    (xi + 1, P(PH / 2, STUFE)[1]),
]
halb = PB / 2 + FLUEGEL


def seite(p, a, b, s):
    return prisma(p, min(s * a, s * b), max(s * a, s * b))


k = trimesh.boolean.union(
    [
        kiste(xi, WAND, -halb, halb, FUSS, OK),
        *[seite(rippe, PB / 2 - RIPPE, PB / 2 + SPIEL + 0.5, s) for s in (-1, 1)],
        *[seite(schulter, PB / 2 + SPIEL, PB / 2 + SPIEL + SCHULTER, s) for s in (-1, 1)],
    ]
)
k = trimesh.boolean.difference(
    [
        k,
        *[zylinder([WAND - 2, s * LOCH_Y, z], [1, 0, 0], 4.3, 12) for s in (-1, 1) for z in LOCH_Z],
        kiste(xi - 1, WAND + 1, -PB / 2 + RIPPE + 6, PB / 2 - RIPPE - 6, 18, OK - 18),
        *[zylinder([M[0], s * M_Y, M[1]], [N[0], 0, N[1]], 3.4, 14) for s in (-1, 1)],
    ]
)
assert k.is_watertight and len(k.split()) == 1
platine = prisma([P(-PH / 2, 0.01), P(PH / 2, 0.01), P(PH / 2, 1.6), P(-PH / 2, 1.6)], -PB / 2, PB / 2)
assert trimesh.boolean.intersection([k, platine]).volume < 0.5, "Platine stößt an"
loet = prisma(
    [P(-PH / 2, -2.5), P(PH / 2, -2.5), P(PH / 2, -0.01), P(-PH / 2, -0.01)],
    -PB / 2 + RIPPE + 0.01,
    PB / 2 - RIPPE - 0.01,
)
assert trimesh.boolean.intersection([k, loet]).volume < 0.01, "Lötstellen stoßen an"
# USB-C-Platine (Stifte in Reihe B bis I, 2,5 mm über der Platine) und Stecker samt Griff, 35 mm lang, müssen frei bleiben
reihe = lambda r: ((REIHEN + 1) / 2 - r) * R
usb = [
    prisma([P(reihe(b), n0), P(reihe(t), n0), P(reihe(t), n1), P(reihe(b), n1)], y0, y1)
    for b, t, n0, n1, y0, y1 in (
        (9.9, 1.1, 4.1, 9.5, 25, PB / 2 + 3),
        (8.4, 2.6, 3.6, 11.6, PB / 2 + 1.5, PB / 2 + 37),
    )
]
koepfe = [zylinder([xi - 2.5, s * LOCH_Y, z], [1, 0, 0], 9, 5) for s in (-1, 1) for z in LOCH_Z]
for u in usb:
    for s in koepfe:
        assert trimesh.boolean.intersection([s, u]).volume < 0.01, "Stecker stößt an eine Schraube in der Wand"
    assert trimesh.boolean.intersection([k, u]).volume < 0.01, "USB-C-Platine oder Stecker stößt an"
# Beilagscheibe 9 mm liegt auf der Platine auf, die Schraube geht daneben vorbei
assert M_Y - 4.5 < PB / 2 - 1 and M_Y - 4.3 / 2 > PB / 2, "Klemmung trifft die Platine nicht oder die Schraube stößt an"
assert LOCH_Y - 4.5 > PB / 2 + SPIEL + SCHULTER, "Schraubenkopf an der Wand stößt an die Rippe"
assert np.all(k.bounds[0][2] >= FUSS - 0.01) and LED[1] < 92, "LED über der Linse"
d = Path(__file__).parent
json.dump(
    dict(
        rippe=rippe,
        platine=[P(-PH / 2, 0), P(PH / 2, 0), P(PH / 2, 1.6), P(-PH / 2, 1.6)],
        led=list(LED),
        ok=OK,
        fuss=FUSS,
        halb=halb,
        pb=PB,
        loch_y=LOCH_Y,
        loch_z=LOCH_Z,
        neigung=NEIGUNG,
    ),
    open(d / "halter.json", "w"),
    default=float,
)
if len(sys.argv) > 1:  # Ordner für die Modelle in Einbaulage, nur fürs Bild
    platine.export(Path(sys.argv[1]) / "platine.stl")
    k.export(Path(sys.argv[1]) / "halter_lage.stl")
druck = k.copy()
druck.apply_transform(trimesh.geometry.align_vectors([1, 0, 0], [0, 0, -1]))
druck.apply_translation(-druck.bounds[0])
druck.export(d / "stl/halter.stl")
print(
    "Druckmaße",
    np.round(druck.extents, 1),
    f"{k.volume / 1000 * 1.24:.0f} g; LED",
    np.round(LED, 1),
    f"Löcher z {LOCH_Z} y ±{LOCH_Y:.1f}, Platine {PB:.1f} x {PH:.1f}",
)
