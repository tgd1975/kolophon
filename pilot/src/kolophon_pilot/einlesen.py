"""Ordner werden zu Aufnahmen, wie der Server sie schreibt (contracts/, Entscheidung 0015).

Die Kennungen folgen aus Sammlung, Ordnername und den Fotos, wie sie vorliegen: Ein zweites
Einlesen erkennt, was schon da ist, und schreibt nichts.
"""
import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import kolophon_contracts as vertrag
from kolophon_core.schwellen import Grenzen
from kolophon_pipeline import bilder, ids, zeit
from kolophon_pipeline.ablage import OrdnerAblage

from . import fotos
from .fehler import Abgelehnt
from .ordner import Ordner

_RAUM = uuid.uuid5(uuid.NAMESPACE_URL, "https://kolophon.invalid/pilot")
# Ein Gerät gibt es nicht; die Aufnahmen kommen von diesem Werkzeug
GERAET = str(uuid.uuid5(_RAUM, "geraet"))


def _kennung(*teile) -> str:
    return str(uuid.uuid5(_RAUM, ids.kanonisch(list(teile))))


def _bild(sammlung: str, original: str) -> str:
    """Folgt nur aus dem Foto: So fällt es auch unter einem anderen Ordnernamen auf."""
    return _kennung("bild", sammlung, original)


def _aufnahme(sammlung: str, ordner: Ordner) -> str:
    return _kennung("aufnahme", sammlung, ordner.name, ordner.art,
                    [(f.boden, f.original) for f in ordner.fotos])


def neue(sammlung: str, gelesen: list[Ordner], ablage: OrdnerAblage) -> list[Ordner]:
    """Was noch nicht eingelesen ist. Ein veränderter Ordner wird abgelehnt: Er zählte doppelt.

    Auch eine Sammlung mit Aufnahmen anderer Geräte: Sie stünden mit im Ergebnis des Pilots.
    """
    da, kaesten, fotos_da, fremde = set(), {}, {}, 0
    for name in ablage.dateien(sammlung, "eingang"):
        datei = json.loads(ablage.lesen(sammlung, f"eingang/{name}"))
        fremde += datei["geraet"] != GERAET
        da.add(datei["aufnahme"])
        kasten = datei["standort"]["kasten"]
        kaesten[kasten] = datei["aufnahme"]
        fotos_da.update({b["bild"]: kasten for b in datei["bilder"]})
    if fremde:
        raise Abgelehnt(f"In der Sammlung {sammlung} liegen Aufnahmen eines anderen Geräts ({fremde}). "
                        "Der Pilot braucht eine eigene Sammlung (--sammlung).")
    offen, fehler = [], []
    for ordner in gelesen:
        if _aufnahme(sammlung, ordner) in da:
            continue
        frueher = {fotos_da[b] for f in ordner.fotos if (b := _bild(sammlung, f.original)) in fotos_da}
        if ordner.name in kaesten:
            fehler.append(f"{ordner.name}: schon eingelesen, die Fotos haben sich seither geändert. "
                          "Zurücklegen, was da war, oder neue Fotos in einen Ordner mit neuem Namen.")
        elif frueher:
            fehler.append(f"{ordner.name}: Fotos daraus sind schon unter {', '.join(sorted(frueher))} "
                          "eingelesen.")
        offen.append(ordner)
    if fehler:
        raise Abgelehnt(*fehler)
    return offen


def schreibe(sammlung: str, ordner: list[Ordner], ablage: OrdnerAblage, grenzen: Grenzen,
             jetzt: datetime) -> None:
    """Erst wird jedes Foto neu geschrieben und zur Seite gelegt; geht eines nicht, kommt nichts an.
    Dann folgen alle Bilder, zuletzt die Abschlussdateien: Erst sie geben eine Aufnahme frei.
    """
    ablage.anlegen(sammlung)
    # Versteckt und in der Sammlung: nicht im Arbeitsspeicher und nicht unter /tmp
    with TemporaryDirectory(prefix=".neu-", dir=ablage.ordner(sammlung)) as zwischen:
        dateien = [_abschluss(sammlung, o, Path(zwischen), grenzen, jetzt) for o in ordner]
        for datei in dateien:
            vertrag.pruefe("ablage/abschluss", datei)
        # Die Sperre der Pipeline: Kein Lauf und keine Sicherung sieht eine halb abgelegte Aufnahme
        with ablage.lauf_sperre(sammlung):
            for bild in (b for datei in dateien for b in datei["bilder"]):
                ablage.speichern(sammlung, bild["datei"], (Path(zwischen) / bild["sha256"]).read_bytes())
            for datei in dateien:
                ablage.speichern(sammlung, f"eingang/{datei['aufnahme']}.json",
                                 ids.kanonisch(datei).encode())


def _abschluss(sammlung: str, ordner: Ordner, zwischen: Path, grenzen: Grenzen,
               jetzt: datetime) -> dict:
    eintraege, zeiten, boden = [], [], 1
    for foto in ordner.fotos:
        daten = foto.pfad.read_bytes()
        if ids.sha256(daten) != foto.original:
            raise Abgelehnt(f"{foto.pfad}: hat sich seit dem Prüfen geändert. Denselben Befehl noch einmal.")
        try:
            inhalt = fotos.ohne_metadaten(daten, foto.endung, grenzen.bild_pixel)
        except bilder.BildUnlesbar:
            raise Abgelehnt(f"{foto.pfad}: Das Bild lässt sich nicht lesen.") from None
        if len(inhalt) > grenzen.bild_bytes:
            raise Abgelehnt(f"{foto.pfad}: nach dem Neuschreiben größer als "
                            f"{grenzen.bild_bytes // 1_000_000} MB, bitte verkleinern (config/grenzen.toml).")
        sha = ids.sha256(inhalt)
        (zwischen / sha).write_bytes(inhalt)
        # Die Zeit der Datei; der Server nähme keine aus der Zukunft an
        aufgenommen = min(datetime.fromtimestamp(foto.pfad.stat().st_mtime, UTC), jetzt)
        zeiten.append(aufgenommen)
        eintrag = {"bild": _bild(sammlung, foto.original), "sha256": sha,
                   "datei": f"bilder/{sha}.{foto.endung}",
                   "aufgenommen": zeit.schreiben(aufgenommen)}
        if foto.boden != boden:
            eintrag["naechster_boden"] = True
            boden = foto.boden
        eintraege.append(eintrag)
    standort = {"kasten": ordner.name}
    if ordner.art == "regalfoto":
        standort["boden"] = "B1"
    return {
        "aufnahme": _aufnahme(sammlung, ordner), "sammlung": sammlung, "geraet": GERAET,
        "art": ordner.art, "standort": standort, "begonnen": zeit.schreiben(min(zeiten)),
        "abgeschlossen": zeit.schreiben(jetzt), "anzahl": len(eintraege), "bilder": eintraege,
    }
