"""Liest config/ und prompts/. Die Werte stehen dort, nicht im Code."""
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from kolophon_core.schwellen import Grenzen, Schwellen, grenzen_lesen, schwellen_lesen

AUFGABEN = ("buchruecken_finden", "ruecken_lesen", "seite_lesen", "ausgabe_waehlen")


@dataclass(frozen=True)
class Prompt:
    version: str
    text: str


@dataclass(frozen=True)
class Konfiguration:
    schwellen: Schwellen
    grenzen: Grenzen
    ki: Mapping
    kataloge: Mapping
    pipeline: Mapping
    prompts: Mapping[str, Prompt]


def _toml(datei: Path) -> dict:
    with datei.open("rb") as offen:
        return tomllib.load(offen)


def laden(config: Path, prompts: Path) -> Konfiguration:
    return Konfiguration(
        schwellen=schwellen_lesen(_toml(config / "schwellen.toml")),
        grenzen=grenzen_lesen(_toml(config / "grenzen.toml")),
        ki=_toml(config / "ki.toml"),
        kataloge=_toml(config / "kataloge.toml"),
        pipeline=_toml(config / "pipeline.toml"),
        prompts={name: Prompt(**_toml(prompts / f"{name}.toml")) for name in AUFGABEN},
    )
