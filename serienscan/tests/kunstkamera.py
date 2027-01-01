"""Eine Kamera ohne Gerät: liefert vorgegebene Bilder, mit der Schnittstelle von `cv2.VideoCapture`."""
import threading
import time

import cv2
import numpy as np


class Kunstkamera:
    def __init__(self, bilder=None, pause=0.005):
        self.bilder = list(bilder or [np.full((1080, 1920, 3), 90, np.uint8)])
        self.pause, self.werte, self.zu = pause, {}, False
        self._sperre, self._nummer = threading.Lock(), 0

    def zeige(self, *bilder):
        """Ab jetzt diese Bilder im Wechsel."""
        with self._sperre:
            self.bilder, self._nummer = list(bilder), 0

    def read(self):
        time.sleep(self.pause)
        with self._sperre:
            if self.zu:
                return False, None
            self._nummer += 1
            return True, self.bilder[self._nummer % len(self.bilder)]

    def set(self, eigenschaft, wert):
        self.werte[eigenschaft] = wert
        return True

    def get(self, eigenschaft):
        return self.werte.get(eigenschaft, 0)

    def isOpened(self):
        return not self.zu

    def release(self):
        self.zu = True

    @property
    def fokus(self):
        return self.werte.get(cv2.CAP_PROP_FOCUS)
