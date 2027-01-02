"""Je Buch eine Seite und dieselbe Geschichte als JSON, dazu die Übersicht."""
import json
import os
import re
from collections.abc import Iterable, Mapping
from dataclasses import asdict, replace
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from kolophon_core.lebenslauf import Lebenslauf, Sammlung, lebenslauf
from kolophon_pipeline import zeit

from . import ordner, seite
from .zugang import ist_bild

_UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_SHA256 = re.compile(r"[0-9a-f]{64}")


def _als_json(l: Lebenslauf) -> str:
    def wandle(wert):
        if isinstance(wert, datetime):
            return zeit.schreiben(wert)
        raise TypeError(type(wert).__name__)

    return json.dumps(asdict(l), ensure_ascii=False, indent=1, default=wandle) + "\n"


def _pruefe(kennungen: Iterable[str], prompts: Iterable[str]) -> None:
    """Beides wird zu Dateinamen."""
    if not all(map(_UUID.fullmatch, kennungen)) or not all(map(_SHA256.fullmatch, prompts)):
        raise ordner.Abgelehnt("Ein Exemplar oder ein Prompt in den Tabellen hat keine gültige Kennung.")


def schreibe(zeilen: Mapping[str, list[dict]], sammlung: str, bilder: Path, ziel: Path, inhalt: str) -> int:
    """`bilder`: der Ordner der Sammlung; `inhalt`: wie bei `ordner.pruefe`. Gibt die Zahl der Bücher."""
    s = Sammlung(zeilen)
    # Vom endgültigen Ort aus: Geschrieben wird zuerst daneben
    weg = os.path.relpath(bilder.resolve(), ziel.resolve())
    da: dict[str, str | None] = {}

    def adresse(datei: str) -> str | None:
        if datei not in da:
            da[datei] = quote(f"{weg}/{datei}") if ist_bild(datei) and (bilder / datei).is_file() else None
        return da[datei]

    kennungen = s.kennungen()
    _pruefe(kennungen, s.prompts)

    def fuelle(neu: Path) -> None:
        for p in s.prompts.values():
            ordner.schreibe(neu / seite.promptdatei(p["prompt_sha256"]), f"{p['text']}\n\n{p['schema']}\n")
        kurz = []
        for kennung in kennungen:
            l = lebenslauf(s, kennung)
            ordner.schreibe(neu / f"{l.exemplar}.html", seite.buch(l, adresse))
            ordner.schreibe(neu / f"{l.exemplar}.json", _als_json(l))
            # Für die Übersicht reicht der Kopf; alle ganz zu halten braucht zu viel Speicher
            kurz.append(replace(l, eintraege=()))
        ordner.schreibe(neu / "index.html", seite.uebersicht(sammlung, kurz, adresse))

    ordner.ersetze(ziel, inhalt, fuelle)
    return len(kennungen)
