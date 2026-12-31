"""Schwellenwerte aus config/schwellen.toml."""
from collections.abc import Mapping
from dataclasses import dataclass, fields


@dataclass(frozen=True)
class Schwellen:
    ueberlappung_mindestens: float
    luecke_ab_rueckenbreiten: float
    massstab_abweichung_hoechstens: float
    antiquariat_vor_jahr: int
    isbn_wahrscheinlich_ab_jahr: int
    historisch_vor_jahr: int
    selten_hoechstens_treffer: int
    sicher_ab_sicherheit: float
    titel_je_sprache: int
    falsche_titel_hoechstens: int
    erfundene_titel_hoechstens: int

    def wert(self, name: str) -> float:
        """Schwelle, auf die eine Regeldatei mit ihrem Namen verweist."""
        if name not in {f.name for f in fields(self)}:
            raise ValueError(f"unbekannte Schwelle: {name}")
        return getattr(self, name)


def schwellen_lesen(daten: Mapping) -> Schwellen:
    erwartet = {f.name for f in fields(Schwellen)}
    if set(daten) != erwartet:
        raise ValueError(f"Schwellen fehlen oder sind unbekannt: {sorted(set(daten) ^ erwartet)}")
    return Schwellen(**daten)
