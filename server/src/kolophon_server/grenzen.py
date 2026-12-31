"""Höchstwerte für Uploads aus config/grenzen.toml."""
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path


@dataclass(frozen=True)
class Grenzen:
    bild_bytes: int
    bild_pixel: int
    bilder_je_aufnahme: int
    json_bytes: int


def lade(pfad: Path) -> Grenzen:
    """Liest die Werte des Servers; die übrigen in der Datei gelten der Pipeline."""
    daten = tomllib.loads(Path(pfad).read_text(encoding="utf-8"))
    werte = {f.name: daten[f.name] for f in fields(Grenzen)}
    if not all(type(w) is int and w > 0 for w in werte.values()):
        raise ValueError(f"Grenzen in {pfad} müssen positive ganze Zahlen sein")
    return Grenzen(**werte)
