"""Macht aus Lesungen Bücher: eines je ISBN, bis sie wieder aus dem Bild ist."""


class Zaehler:
    def __init__(self, gleiche: int, weg: float):
        self._gleiche, self._weg = gleiche, weg
        self.liegt: str | None = None  # die schon gezählte, die noch vor der Kamera ist
        self._gesehen = 0.0
        self._kandidat: str | None = None
        self._male = 0

    def verwirf(self) -> None:
        """Etwas Widersprüchliches: Die Lesungen davor zählen nicht mehr."""
        self._kandidat, self._male = None, 0

    def nimm(self, isbn: str | None, jetzt: float) -> bool:
        """True genau dann, wenn jetzt ein Buch zu zählen ist."""
        if self.liegt and jetzt - self._gesehen > self._weg:
            self.liegt = None
        if isbn is None:
            return False
        if isbn == self.liegt:
            self._gesehen = jetzt
            return False
        self._male = self._male + 1 if isbn == self._kandidat else 1
        self._kandidat = isbn
        if self._male < self._gleiche:
            return False
        self.liegt, self._gesehen, self._kandidat, self._male = isbn, jetzt, None, 0
        return True
