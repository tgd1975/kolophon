"""Die Webcam unter Linux: finden, öffnen, immer nur das jüngste Bild halten."""
import threading
from pathlib import Path

import cv2

_SYS = Path("/sys/class/video4linux")


class KeineKamera(Exception):
    pass


def kameras(wurzel: Path = _SYS) -> list[tuple[int, str]]:
    gefunden = []
    for ordner in sorted(wurzel.glob("video*"), key=lambda p: int(p.name[5:])):
        if (ordner / "index").read_text().strip() == "0":  # die übrigen liefern nur Zusatzdaten
            gefunden.append((int(ordner.name[5:]), (ordner / "name").read_text().strip()))
    return gefunden


def waehle(gefunden: list[tuple[int, str]], konfig) -> tuple[int, str]:
    def hat(name: str, woerter) -> bool:
        return any(w in name.lower() for w in woerter)

    extern = [k for k in gefunden if not hat(k[1], konfig["eingebaut"])]
    if not extern:
        raise KeineKamera("Keine angesteckte Webcam gefunden, nur die eingebaute.")
    return next((k for k in extern if hat(k[1], konfig["bevorzugt"])), extern[0])


def oeffne(nummer: int | None, konfig) -> cv2.VideoCapture:
    if nummer is None:
        nummer = waehle(kameras(), konfig)[0]
    quelle = cv2.VideoCapture(nummer, cv2.CAP_V4L2)
    quelle.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    quelle.set(cv2.CAP_PROP_FRAME_WIDTH, konfig["breite"])
    quelle.set(cv2.CAP_PROP_FRAME_HEIGHT, konfig["hoehe"])
    quelle.set(cv2.CAP_PROP_FPS, konfig["bilder_je_sekunde"])
    if not quelle.isOpened():
        raise KeineKamera("Die Kamera lässt sich nicht öffnen. Verwendet sie gerade ein anderes Programm?")
    return quelle


class Neuestes:
    """Liest nebenher, damit sich beim Auswerten nichts anstaut."""

    def __init__(self, quelle):
        self.quelle, self.bild, self.nummer, self.aus = quelle, None, 0, False
        self._faden = threading.Thread(target=self._lies, daemon=True)
        self._faden.start()

    def _lies(self) -> None:
        while not self.aus:
            ok, bild = self.quelle.read()
            if not ok:
                break
            self.bild, self.nummer = bild, self.nummer + 1
        self.aus = True

    def ende(self) -> None:
        self.aus = True
        self._faden.join(5)
        self.quelle.release()
