"""Was aus config/, der Umgebung und der Schlüsseldatei kommt."""
import stat
import tomllib
from collections.abc import Mapping, MutableMapping
from pathlib import Path

WURZEL = Path(__file__).resolve().parents[3]  # das Repository
SCHLUESSEL_VARIABLE = "KOLOPHON_GERAETESCHLUESSEL"
SCHLUESSELDATEI = Path.home() / ".config" / "kolophon" / "serienscan.token"


class Fehlt(Exception):
    pass


def daten_erlaubt(ordner: Path) -> bool:
    """Im Repository nur unter data/: Das schließt Git aus."""
    ordner = ordner.resolve()
    return not ordner.is_relative_to(WURZEL) or ordner.is_relative_to(WURZEL / "data")


def konfiguration(ordner: Path = WURZEL / "config") -> dict:
    """config/serienscan.toml, dazu die Kataloge unter `kataloge`."""
    werte = {}
    for name in ("serienscan", "kataloge"):
        with (ordner / f"{name}.toml").open("rb") as datei:
            werte[name] = tomllib.load(datei)
    return {**werte["serienscan"], "kataloge": werte["kataloge"]}


def schluesseldateien(genannt: list[Path] | None, umgebung: Mapping[str, str],
                      ordner: Path = SCHLUESSELDATEI.parent) -> list[Path]:
    """Je Sammlung eine Datei: die genannten, sonst alle `serienscan*.token` im Ordner, die ohne
    Zusatz zuerst. Ein Schlüssel aus der Umgebung gilt allein."""
    uebliche = ordner / SCHLUESSELDATEI.name
    if SCHLUESSEL_VARIABLE in umgebung:
        return (genannt or [uebliche])[:1]
    if genannt:
        return list(genannt)
    muster = f"{SCHLUESSELDATEI.stem}*{SCHLUESSELDATEI.suffix}"
    return sorted(ordner.glob(muster), key=lambda d: (d.name != uebliche.name, d.name)) or [uebliche]


def schluessel(datei: Path, umgebung: MutableMapping[str, str]) -> str:
    """Aus der Umgebung (und dort entfernt, damit kein Unterprozess ihn erbt), sonst aus `datei`.

    Die Meldungen nennen nie den Inhalt.
    """
    wert = umgebung.pop(SCHLUESSEL_VARIABLE, None)
    woher = SCHLUESSEL_VARIABLE if wert is not None else datei
    if wert is None:
        try:
            angaben = datei.stat()
            if not stat.S_ISREG(angaben.st_mode):
                raise Fehlt(f"{datei} ist keine Datei.")
            if stat.S_IMODE(angaben.st_mode) & 0o077:
                raise Fehlt(f"{datei} dürfen auch andere lesen: chmod 600 {datei}")
            wert = datei.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            raise Fehlt(
                f"Kein Geräteschlüssel: {datei} fehlt, und {SCHLUESSEL_VARIABLE} ist nicht gesetzt.") from None
    wert = wert.strip()
    if not wert or not all("!" <= z <= "~" for z in wert):
        raise Fehlt(f"Der Geräteschlüssel in {woher} ist leer oder enthält Zeichen, die nicht hineingehören.")
    return wert
