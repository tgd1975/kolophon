"""Künstliche Kamerabilder: Strichcode und gedruckte ISBN, gezeichnet. Alle Nummern sind erfunden."""
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ISBN = "9783000000003"
ANDERE = "9783000000010"
ROT = (190, 30, 40)  # RGB
WEISS = (255, 255, 255)

_L = ("0001101", "0011001", "0010011", "0111101", "0100011",
      "0110001", "0101111", "0111011", "0110111", "0001011")
_MUSTER = ("LLLLLL", "LLGLGG", "LLGGLG", "LLGGGL", "LGLLGG",
           "LGGLLG", "LGGGLL", "LGLGLG", "LGLGGL", "LGGLGL")


def _striche(isbn: str) -> str:
    r = [c.translate(str.maketrans("01", "10")) for c in _L]
    g = [c[::-1] for c in r]
    links = "".join((_L if art == "L" else g)[int(z)] for art, z in zip(_MUSTER[int(isbn[0])], isbn[1:7]))
    return "101" + links + "01010" + "".join(r[int(z)] for z in isbn[7:]) + "101"


def strichcode(isbn=ISBN, modul=4, hoehe=220, grund=WEISS) -> np.ndarray:
    """BGR, mit Ruhezone."""
    striche = _striche(isbn)
    rand = 12 * modul
    bild = np.zeros((hoehe + 2 * rand, len(striche) * modul + 2 * rand, 3), np.uint8)
    bild[:] = grund[::-1]
    for i, s in enumerate(striche):
        if s == "1":
            bild[rand:rand + hoehe, rand + i * modul:rand + (i + 1) * modul] = 0
    return bild


def aufdruck(text: str, groesse=44, grund=WEISS) -> np.ndarray:
    schrift = ImageFont.load_default(size=groesse)
    l, o, r, u = schrift.getbbox(text)
    bild = Image.new("RGB", (int(r - l) + 60, int(u - o) + 50), grund)
    ImageDraw.Draw(bild).text((30 - l, 25 - o), text, font=schrift, fill=(0, 0, 0))
    return np.array(bild)[:, :, ::-1].copy()


def gedreht(bild: np.ndarray, grad: float) -> np.ndarray:
    h, b = bild.shape[:2]
    m = cv2.getRotationMatrix2D((b / 2, h / 2), grad, 1.0)
    cos, sin = abs(m[0, 0]), abs(m[0, 1])
    nb, nh = int(h * sin + b * cos), int(h * cos + b * sin)
    m[0, 2] += nb / 2 - b / 2
    m[1, 2] += nh / 2 - h / 2
    return cv2.warpAffine(bild, m, (nb, nh), borderValue=(90, 90, 90))


def kamerabild(*teile, breite=1920, hoehe=1080, grund=90) -> np.ndarray:
    """`teile`: (Bild, x, y) mit der linken oberen Ecke."""
    ganz = np.full((hoehe, breite, 3), grund, np.uint8)
    for teil, x, y in teile:
        h, b = teil.shape[:2]
        ganz[y:y + h, x:x + b] = teil
    return ganz


def mittig(teil: np.ndarray) -> np.ndarray:
    h, b = teil.shape[:2]
    return kamerabild((teil, (1920 - b) // 2, (1080 - h) // 2))


def grau_rot(bild: np.ndarray) -> np.ndarray:
    return bild[:, :, 2].copy()
