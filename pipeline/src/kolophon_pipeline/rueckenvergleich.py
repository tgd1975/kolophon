"""`ki/ruecken_vergleichen`: Sind das zweimal derselbe Buchrücken? Der ältere zuerst."""
import logging

from kolophon_core.sichtungen import Urteil

from . import bilder, ids
from .kontext import Kontext
from .ki import Offen
from .vorbereiten import bilddatei

AUFGABE = "ruecken_vergleichen"
protokoll = logging.getLogger("kolophon_pipeline")


def eingabe(alt: str, neu: str) -> str:
    return ids.sha256(alt + neu)


class Vergleiche:
    """`(älterer, neuerer Rücken)` als Prüfsummen. None: Die Antwort steht noch aus.

    `fragen`: das Modell auch fragen, sonst zählt nur Gespeichertes.
    """

    def __init__(self, k: Kontext, *, fragen: bool):
        self.k, self.fragen = k, fragen
        self._dateien: dict[str, str] | None = None
        self._je: dict[tuple[str, str], str | None] = {}

    def __call__(self, alt: str, neu: str) -> str | None:
        if (alt, neu) not in self._je:
            self._je[alt, neu] = self._urteil(alt, neu)
        return self._je[alt, neu]

    def _bild(self, sha: str) -> bytes | None:
        if self._dateien is None:
            self._dateien = {f["sha256"]: f["datei"] for f in self.k.tabellen.lesen("fotos")}
        return self.k.lies(self._dateien.get(sha) or bilddatei(sha))

    def _urteil(self, alt: str, neu: str) -> str | None:
        k, frage = self.k, eingabe(alt, neu)
        if (antwort := k.ki.erledigt(AUFGABE, frage)) is None:
            if self.fragen:
                eines, anderes = self._bild(alt), self._bild(neu)
                try:
                    bild = bilder.untereinander(
                        eines or b"", anderes or b"", k.konfig.grenzen.bild_pixel,
                        k.konfig.pipeline["bild_kante_hoechstens"])
                except bilder.BildUnlesbar:
                    protokoll.warning("Rückenvergleich ohne Bild: Eines fehlt oder ist unlesbar")
                    return str(Urteil.UNKLAR)
                ergebnis = k.ki.frage(AUFGABE, frage, None, bild=bild)
                antwort = None if isinstance(ergebnis, Offen) else ergebnis
            if antwort is None:
                return str(Urteil.UNKLAR) if self._aufgegeben(frage) else None
        daten, schwellen = antwort.daten, k.konfig.schwellen
        urteil, ab = {
            "gleich": (Urteil.PASST, schwellen.vergleich_gleich_ab),
            "verschieden": (Urteil.VERSCHIEDEN, schwellen.vergleich_verschieden_ab),
        }.get(daten["urteil"], (Urteil.UNKLAR, 0.0))
        return str(urteil if daten["selbsteinschaetzung"] >= ab else Urteil.UNKLAR)

    def _aufgegeben(self, frage: str) -> bool:
        return (self.k.ki.einmal_aufgegeben(AUFGABE, frage)
                or self.k.ki.versuche(AUFGABE, frage) >= self.k.konfig.ki["versuche_bis_aufgegeben"])
