"""Je Buch eine Seite und dieselbe Geschichte als JSON, dazu die Übersicht."""
import json
import os
from collections.abc import Mapping
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from kolophon_core.lebenslauf import Lebenslauf, Sammlung, lebenslauf
from kolophon_pipeline import zeit

from . import ordner, seite


def _als_json(l: Lebenslauf) -> str:
    def wandle(wert):
        if isinstance(wert, datetime):
            return zeit.schreiben(wert)
        raise TypeError(type(wert).__name__)

    return json.dumps(asdict(l), ensure_ascii=False, indent=1, default=wandle) + "\n"


def schreibe(zeilen: Mapping[str, list[dict]], sammlung: str, bilder: Path, ziel: Path) -> int:
    """`bilder`: der Ordner der Sammlung. Gibt die Zahl der Bücher."""
    s = Sammlung(zeilen)
    # Vom endgültigen Ort aus: Geschrieben wird zuerst daneben
    weg = os.path.relpath(bilder.resolve(), ziel.resolve())
    da: dict[str, str | None] = {}

    def adresse(datei: str) -> str | None:
        if datei not in da:
            da[datei] = quote(f"{weg}/{datei}") if (bilder / datei).is_file() else None
        return da[datei]

    alle = [lebenslauf(s, kennung) for kennung in s.kennungen()]

    def fuelle(neu: Path) -> None:
        for l in alle:
            ordner.schreibe(neu / f"{l.exemplar}.html", seite.buch(l, adresse))
            ordner.schreibe(neu / f"{l.exemplar}.json", _als_json(l))
        ordner.schreibe(neu / "index.html", seite.uebersicht(sammlung, alle, adresse))

    ordner.ersetze(ziel, fuelle)
    return len(alle)
