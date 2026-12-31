"""Die Seiten einzeln aufgenommener Bücher lesen."""
from ..ki import Offen
from ..kontext import Kontext
from ..vorbereiten import foto_fuer_modell
from .dateien import protokoll


def lauf(k: Kontext) -> None:
    fotos = {f["bild"]: f for f in k.tabellen.lesen("fotos")}
    for seite in sorted(k.tabellen.lesen("buchseiten"), key=lambda s: (s["aufnahme"], s["bild"])):
        sha = seite["sha256"]
        if k.ki.gespeichert("seite_lesen", sha) is not None and not k.ki.neu:
            continue
        eingabe = foto_fuer_modell(k, fotos[seite["bild"]]["datei"])
        if eingabe is None:
            k.unlesbar.add(seite["bild"])
            continue
        ergebnis = k.ki.frage("seite_lesen", sha, seite["aufnahme"], bild=eingabe)
        if isinstance(ergebnis, Offen):
            k.gruende[seite["bild"]] = ergebnis.grund
            protokoll.info("Aufnahme %s, Bild %s: %s", seite["aufnahme"], seite["bild"], ergebnis.grund)
        k.ki.spuelen()
