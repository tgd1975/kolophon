# /// script
# requires-python = ">=3.11"
# dependencies = ["trimesh", "manifold3d", "numpy", "scipy"]
# ///
"""Gegenstreifen für außen (mit Taschen für M4-Muttern), Abstandshalter für den Köcher und zwei Scheiben für ein Drehpoti.
Maße in mm, alles flach gedruckt."""

import json
from pathlib import Path
import numpy as np, trimesh

DICK, TASCHE, SW = 5.0, 3.2, 7.3  # Mutter M4: 7 Schlüsselweite, 3,2 hoch
d = Path(__file__).parent


def kiste(x, y, z, m=(0, 0, 0)):
    b = trimesh.creation.box([x, y, z])
    b.apply_translation(m)
    return b


def streifen(name, lang, loecher, hoch=16.0):
    weg = []
    for x in loecher:
        c = trimesh.creation.cylinder(radius=2.15, height=20, sections=40)
        c.apply_translation([x, 0, 0])
        weg.append(c)
        m = trimesh.creation.cylinder(radius=SW / 3**0.5, height=TASCHE + 1, sections=6)
        m.apply_translation([x, 0, DICK - TASCHE + (TASCHE + 1) / 2])
        weg.append(m)
    k = trimesh.boolean.difference([kiste(lang, hoch, DICK, (0, 0, DICK / 2)), *weg])
    assert k.is_watertight and len(k.split()) == 1
    k.export(d / "stl" / name)
    print(name, np.round(k.extents, 1), f"{k.volume / 1000 * 1.24:.0f} g")


HL, KO = (json.loads((d / f"{n}.json").read_text()) for n in ("halter", "koecher"))
streifen("gegenstreifen-licht.stl", 2 * HL["halb"], (-HL["loch_y"], HL["loch_y"]))

streifen("gegenstreifen-kamera.stl", KO["breit"], KO["loch_y"])
# Abstandshalter: nur beim Einbau gebraucht, darum ein dünner Rahmen. Vom Falz bis zum Köcher, das mittlere Feld ist
# zugleich die Schablone fürs Kabelloch 30 x 18
breit, hoch, steg, dick = KO["breit"], round(KO["unten"]), 5.0, 1.0
feld = breit / 2 - steg - (15 + steg)
k = trimesh.boolean.difference(
    [
        kiste(breit, hoch, dick, (0, hoch / 2, dick / 2)),
        kiste(30, 18, 20, (0, 14, 0)),
        *[kiste(feld, 18, 20, (s * (15 + steg + feld / 2), 14, 0)) for s in (-1, 1)],
    ]
)
assert k.is_watertight and len(k.split()) == 1
k.export(d / "stl/abstandshalter.stl")
print("abstandshalter.stl", np.round(k.extents, 1), f"{k.volume / 1000 * 1.24:.0f} g")


def scheibe(name, *loecher, aussen=50.0, dick=2.0):  # Löcher: (x, Durchmesser)
    weg = []
    for x, durchmesser in loecher:
        c = trimesh.creation.cylinder(radius=durchmesser / 2, height=20, sections=72)
        c.apply_translation([x, 0, 0])
        weg.append(c)
    k = trimesh.creation.cylinder(radius=aussen / 2, height=dick, sections=96)
    k.apply_translation([0, 0, dick / 2])
    k = trimesh.boolean.difference([k, *weg])
    assert k.is_watertight and len(k.split()) == 1
    k.export(d / "stl" / name)
    print(name, np.round(k.extents, 1), f"{k.volume / 1000 * 1.24:.0f} g")


# zum Ankleben: außen hält die Scheibe das Poti (Gewinde M7, beidseitig Platz für die Nase gegen Verdrehen), innen ein Ring
scheibe("potischeibe-aussen.stl", (0, 7.5), (-7.8, 3.5), (7.8, 3.5))
scheibe("potischeibe-innen.stl", (0, 30.0))
