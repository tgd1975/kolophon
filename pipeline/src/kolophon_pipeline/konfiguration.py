"""Liest config/ und prompts/. Die Werte stehen dort, nicht im Code."""
import hashlib
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from kolophon_core.schwellen import Grenzen, Schwellen, grenzen_lesen, schwellen_lesen
from kolophon_core.verkaufsregeln import Verkaufsregeln, verkaufsregeln_lesen

AUFGABEN = ("buchruecken_finden", "ruecken_lesen", "seite_lesen", "ausgabe_waehlen",
            "buch_einordnen", "ruecken_vergleichen")
# Je Aufruf ein Thread und ein Bild im Speicher
GLEICHZEITIG_HOECHSTENS = 32
GEDULD_HOECHSTENS = 900


@dataclass(frozen=True)
class Prompt:
    version: str
    text: str
    # Wie lange das Modell vor der Antwort nachdenkt; None: Vorgabe des Modells. Es ändert
    # Ergebnis und Kosten, deshalb gehört es zur Version des Prompts.
    nachdenken: str | None = None


@dataclass(frozen=True)
class Konfiguration:
    schwellen: Schwellen
    grenzen: Grenzen
    ki: Mapping
    kataloge: Mapping
    pipeline: Mapping
    prompts: Mapping[str, Prompt]
    verkauf: Verkaufsregeln
    pruefsumme: str = ""  # aller gelesenen Dateien


def _toml(datei: Path, summe) -> dict:
    inhalt = datei.read_bytes()
    summe.update(f"{datei.name}:{len(inhalt)}:".encode() + inhalt)
    return tomllib.loads(inhalt.decode())


def _ki_lesen(werte: dict) -> dict:
    zahl = werte["gleichzeitige_aufrufe"]
    if type(zahl) is not int or not 1 <= zahl <= GLEICHZEITIG_HOECHSTENS:
        # Bei 0 fragte der Lauf nichts und nähme auch Gespeichertes nicht
        raise ValueError(f"ki.toml: gleichzeitige_aufrufe muss von 1 bis {GLEICHZEITIG_HOECHSTENS} gehen")
    geduld = werte["zu_viele_anfragen_geduld_sekunden"]
    if type(geduld) not in (int, float) or not 0 <= geduld <= GEDULD_HOECHSTENS:
        # Mit `inf` oder `nan` gäbe ein Lauf nie auf und hielte die Sammlung gesperrt
        raise ValueError(
            f"ki.toml: zu_viele_anfragen_geduld_sekunden muss von 0 bis {GEDULD_HOECHSTENS} gehen")
    return werte


def laden(config: Path, prompts: Path) -> Konfiguration:
    summe = hashlib.sha256()
    return Konfiguration(
        schwellen=schwellen_lesen(_toml(config / "schwellen.toml", summe)),
        grenzen=grenzen_lesen(_toml(config / "grenzen.toml", summe)),
        ki=_ki_lesen(_toml(config / "ki.toml", summe)),
        kataloge=_toml(config / "kataloge.toml", summe),
        pipeline=_toml(config / "pipeline.toml", summe),
        prompts={name: Prompt(**_toml(prompts / f"{name}.toml", summe)) for name in AUFGABEN},
        verkauf=verkaufsregeln_lesen(_toml(config / "verkaufsregeln.toml", summe)),
        pruefsumme=summe.hexdigest(),  # zuletzt, wenn alles gelesen ist
    )
