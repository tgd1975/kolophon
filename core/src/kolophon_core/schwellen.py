"""Schwellenwerte aus config/schwellen.toml und Obergrenzen aus config/grenzen.toml."""
from collections.abc import Mapping
from dataclasses import dataclass, fields


@dataclass(frozen=True)
class Schwellen:
    ueberlappung_mindestens: float
    luecke_ab_rueckenbreiten: float
    massstab_abweichung_hoechstens: float
    bildrand_hoechstens: float
    neuer_boden_ab_bewegung: float
    antiquariat_vor_jahr: int
    lexikon_alt_vor_jahr: int
    isbn_wahrscheinlich_ab_jahr: int
    sicher_ab_sicherheit: float
    titel_je_sprache: int
    falsche_titel_hoechstens: int
    erfundene_titel_hoechstens: int
    durchgang_pause_minuten: int
    vergleich_gleich_ab: float
    vergleich_verschieden_ab: float
    titel_aehnlich_ab: float

    def wert(self, name: str) -> float:
        """Schwelle, auf die eine Regeldatei mit ihrem Namen verweist."""
        if name not in {f.name for f in fields(self)}:
            raise ValueError(f"unbekannte Schwelle: {name}")
        return getattr(self, name)


@dataclass(frozen=True)
class Grenzen:
    bild_bytes: int
    bild_pixel: int
    bilder_je_aufnahme: int
    json_bytes: int
    funde_je_foto: int


def schwellen_lesen(daten: Mapping) -> Schwellen:
    return _lesen(Schwellen, daten)


def grenzen_lesen(daten: Mapping) -> Grenzen:
    return _lesen(Grenzen, daten)


def _lesen(klasse, daten: Mapping):
    erwartet = {f.name for f in fields(klasse)}
    if set(daten) != erwartet:
        raise ValueError(
            f"{klasse.__name__} fehlen oder sind unbekannt: {sorted(set(daten) ^ erwartet)}"
        )
    return klasse(**daten)
