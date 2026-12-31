"""Was sich je Umgebung unterscheidet, aus config/server.toml."""
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Einstellungen:
    backend: str = "lokal"  # nur zum Anzeigen
    mindestversion_app: str = "0.0.0"
    basispfad: str = ""  # "/api", wenn die Databricks App die Anmeldung per Token verlangt
    pipeline_befehl: tuple[str, ...] = ()
    pipeline_protokoll: str | None = None


def lade(pfad: Path) -> Einstellungen:
    daten = tomllib.loads(Path(pfad).read_text(encoding="utf-8"))
    pipeline = daten.pop("pipeline", {})
    befehl = pipeline.pop("befehl", [])
    if not isinstance(befehl, list) or not all(isinstance(t, str) for t in befehl):
        raise ValueError("pipeline.befehl ist eine Liste von Texten, ohne Shell")
    werte = Einstellungen(
        **daten, pipeline_befehl=tuple(befehl),
        **{f"pipeline_{name}": wert for name, wert in pipeline.items()},
    )
    if not re.fullmatch(r"(/[a-z0-9]+)*", werte.basispfad):
        raise ValueError("basispfad ist leer oder beginnt mit /")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", werte.mindestversion_app):
        raise ValueError("mindestversion_app ist eine Version wie 1.2.3")
    return werte
