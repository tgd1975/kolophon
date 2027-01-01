# /// script
# requires-python = ">=3.11"
# ///
"""Schreibt den Lötplan licht/hardware/boards/main.toml: 63 x 18 Löcher, LEDs genau in der Mitte, USB-Buchse nach rechts."""

import json
from pathlib import Path

REIHEN = 18


def col(c):
    s = ""
    while c:
        c, r = divmod(c - 1, 26)
        s = chr(65 + r) + s
    return s


h = lambda c, r: f"{col(c)}{r}"
b = [
    "# Lötplan: Europlatine 160 mm lang, auf 18 Lochreihen geschnitten, ein Lötauge je Loch.",
    "# Von oben gesehen, A1 links oben, Buchse rechts.",
    "[perfboard]",
    'kind = "pad-per-hole"',
    f"holes = [63, {REIHEN}]",
    "",
]
LED = [11 + 6 * i for i in range(8)] + [
    14,
    50,
]  # D9 und D10 zwischen den äußeren: hellt den Rand auf. Mitte: Spalte 32 von 63, Reihe 9/10 von 18
b += [
    "[place]",
    f'J1 = {{ at = "{h(56, 10)}", rot = 270 }}',
]  # Plus auf Reihe 3, Minus auf Reihe 10, wie die Leiterzüge
for i, c in enumerate(LED, 1):
    b += [
        f'R{i if i < 9 else i + 2} = {{ at = "{h(c, 3)}", rot = 270, span = 4 }}',
        f'D{i} = {{ anode = "{h(c, 9)}", cathode = "{h(c, 10)}" }}',
    ]
b += [f'R9 = {{ at = "{h(54, 4)}", rot = 270, span = 4 }}', f'R10 = {{ at = "{h(55, 9)}", rot = 270, span = 7 }}', ""]


def wire(n, *p):
    b.extend(["[[wire]]", f'net = "{n}"', f"path = {json.dumps([h(*q) for q in p])}", ""])


wire("VBUS", (11, 3), (56, 3))
wire("GND", (11, 10), (56, 10))
for i, c in enumerate(LED, 1):
    wire(f"LED{i}", (c, 7), (c, 9))
wire("CC1", (56, 4), (54, 4))
wire("GND", (54, 8), (54, 10))
wire("CC2", (56, 9), (55, 9))
wire("GND", (55, 16), (55, 10))
(Path(__file__).parent / "licht/hardware/boards/main.toml").write_text("\n".join(b) + "\n")
