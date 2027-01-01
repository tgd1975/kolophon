"""Die Seiten einzeln aufgenommener Bücher lesen."""
from collections import deque

from ..ki import Frage, Offen
from ..kontext import Kontext
from ..vorbereiten import foto_fuer_modell
from .dateien import protokoll


def lauf(k: Kontext) -> None:
    fotos = {f["bild"]: f for f in k.tabellen.lesen("fotos")}
    reihenfolge = lambda s: (
        k.ki.blieb_ohne_antwort("seite_lesen", s["sha256"]), s["aufnahme"], s["bild"])

    def frage_zu(seite: dict) -> Frage | None:
        sha = seite["sha256"]
        if k.ki.gespeichert("seite_lesen", sha) is not None and not k.ki.neu:
            return None
        eingabe = foto_fuer_modell(k, fotos[seite["bild"]]["datei"])
        if eingabe is None:
            k.unlesbar.add(seite["bild"])
            return None
        return Frage("seite_lesen", sha, seite["aufnahme"], bild=eingabe)

    reihe = deque(sorted(k.tabellen.lesen("buchseiten"), key=reihenfolge))
    for seite, ergebnis in k.ki.der_reihe_nach(reihe, frage_zu):
        if isinstance(ergebnis, Offen):
            k.gruende[seite["bild"]] = ergebnis.grund
            protokoll.info("Aufnahme %s, Bild %s: %s", seite["aufnahme"], seite["bild"], ergebnis.grund)
        k.ki.spuelen()
