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
    pipeline_zeitgrenze_sekunden: int = 21_600
    pipeline_nachfrist_sekunden: int = 30  # nach Strg+C, dann SIGKILL
    mindestens_frei_bytes: int = 1_000_000_000
    bilder_gleichzeitig: int = 4  # so viele Uploads liegen höchstens zugleich im Speicher
    tabellen_zeitgrenze_sekunden: int = 15  # je Anfrage für alle Lesevorgänge, danach 503
    tabellen_offen_hoechstens: int = 8  # so viele Lesevorgänge zugleich, darüber sofort 503
    upload_stueck_sekunden: int = 15  # so lange darf ein Körper stocken
    beenden_sekunden: int = 30  # so lange warten laufende Anfragen beim Beenden
    upload_sekunden: int = 600  # und so lange insgesamt dauern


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
    for name, mindestens in (("pipeline_zeitgrenze_sekunden", 1), ("pipeline_nachfrist_sekunden", 0),
                             ("mindestens_frei_bytes", 0),
                             ("bilder_gleichzeitig", 1), ("tabellen_zeitgrenze_sekunden", 1),
                             ("upload_stueck_sekunden", 1), ("upload_sekunden", 1),
                             ("tabellen_offen_hoechstens", 1), ("beenden_sekunden", 1)):
        wert = getattr(werte, name)
        if type(wert) is not int or wert < mindestens:
            raise ValueError(f"{name} ist eine ganze Zahl ab {mindestens}")
    if werte.pipeline_protokoll and not Path(werte.pipeline_protokoll).is_absolute():
        raise ValueError("pipeline.protokoll ist ein absoluter Pfad")
    return werte
