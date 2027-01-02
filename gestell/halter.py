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
REIHEN, R = 24, 2.54  # Lochreihen A bis X von der Wand weg, LEDs zwischen I und J
# Gemessen ab der Mitte des Bretts: Reihe X; die vier Ecklöcher, oben 2,3 mm über Reihe A, unten auf Höhe von X
REIHE_X, ECKE_Y, ECKE_S = -30.7, 41.0, (-30.7, 30.0)
SCHRAUBE, TIEF = 2.5, 9.0  # Kernloch: Schrauben M3 schneiden sich das Gewinde selbst
DURCH = 3.4  # Langlöcher für M3
STEG = 5.0  # so viel bleibt von der Rückenplatte zwischen den Rippen oben und unten stehen
PLATTE, RIPPE, FLUEGEL, LUFT = 3.0, 7.0, 14.0, 4.0  # LUFT: Platz für Lötstellen zwischen Platine und Rückenplatte
a = math.radians(NEIGUNG)
N = np.array([-math.sin(a), math.cos(a)])
AUF = np.array([math.cos(a), math.sin(a)])
OBEN = np.array([WAND - PLATTE - LUFT, UK + 1 + PH * AUF[1]])
UNTEN = OBEN - PH * AUF
MITTE = (OBEN + UNTEN) / 2
reihe = lambda r: REIHE_X + (REIHEN - r) * R  # Lage einer Reihe, A = 1
LED = MITTE + AUF * reihe(9.5) + N * (1.6 + 4)
# je Seite ein Langloch mit zwei Schrauben, wie beim Köcher; LOCH_Z: die Löcher in der Wand
LANGLOCH, VERSTELLEN = (8.0, OK - 8), 5.0
LOCH_Z = (LANGLOCH[0] + VERSTELLEN, LANGLOCH[1] - VERSTELLEN)
LOCH_Y = PB / 2 + FLUEGEL - 7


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
rippe = [(xi + 1, FUSS), (UNTEN[0], FUSS), tuple(UNTEN), tuple(OBEN), (xi + 1, OBEN[1])]
halb = PB / 2 + FLUEGEL


def seite(p, a, b, s):
    return prisma(p, min(s * a, s * b), max(s * a, s * b))


k = trimesh.boolean.union(
    [
        kiste(xi, WAND, -halb, halb, FUSS, OK),
        *[seite(rippe, PB / 2 - RIPPE, PB / 2, s) for s in (-1, 1)],
    ]
)
k = trimesh.boolean.difference(
    [
        k,
        *[zylinder([WAND - 2, s * LOCH_Y, z], [1, 0, 0], DURCH, 12) for s in (-1, 1) for z in LANGLOCH],
        *[kiste(xi - 1, WAND + 1, s * LOCH_Y - DURCH / 2, s * LOCH_Y + DURCH / 2, *LANGLOCH) for s in (-1, 1)],
        kiste(xi - 1, WAND + 1, -PB / 2 + RIPPE, PB / 2 - RIPPE, STEG, OK - STEG),
        *[
            zylinder([P(e, 0)[0], s * ECKE_Y, P(e, 0)[1]], [N[0], 0, N[1]], SCHRAUBE, 2 * TIEF)
            for s in (-1, 1)
            for e in ECKE_S
        ],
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
# USB-C-Platine (Stifte in Reihe M bis T, 2,5 mm über der Platine) und Stecker samt Griff, 35 mm lang, müssen frei bleiben
usb = [
    prisma([P(reihe(b), n0), P(reihe(t), n0), P(reihe(t), n1), P(reihe(b), n1)], y0, y1)
    for b, t, n0, n1, y0, y1 in (
        (20.9, 12.1, 4.1, 9.5, 25, PB / 2 + 3),
        (19.4, 13.6, 3.6, 11.6, PB / 2 + 1.5, PB / 2 + 37),
    )
]
koepfe = [zylinder([xi - 2.5, s * LOCH_Y, z], [1, 0, 0], 7, 5) for s in (-1, 1) for z0 in LOCH_Z for z in (z0 - VERSTELLEN, z0, z0 + VERSTELLEN)]
for u in usb:
    for s in koepfe:
        assert trimesh.boolean.intersection([s, u]).volume < 0.01, "Stecker stößt an eine Schraube in der Wand"
    assert trimesh.boolean.intersection([k, u]).volume < 0.01, "USB-C-Platine oder Stecker stößt an"
# Köpfe der Schrauben M3 in den Ecken: 6 mm breit, beliebig hoch, und 3 mm Abstand für den Schraubendreher
for s in (-1, 1):
    for e in ECKE_S:
        kopf = zylinder([P(e, 10)[0], s * ECKE_Y, P(e, 10)[1]], [N[0], 0, N[1]], 6 + 2 * 3, 18)
        for u in usb:
            assert trimesh.boolean.intersection([kopf, u]).volume < 0.01, "Schraube der Platine stößt an die USB-C-Platine"
assert LOCH_Y - 4.5 > PB / 2 + 1, "Schraubenkopf an der Wand stößt an die Rippe"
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
        raster=R,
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
    f"Löcher z {LOCH_Z} y ±{LOCH_Y:.1f}, Höhe ±{VERSTELLEN:.0f} verstellbar, Platine {PB:.1f} x {PH:.1f}",
)
