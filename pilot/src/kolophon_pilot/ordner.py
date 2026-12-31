"""Ein Ordner mit Fotos: je Unterordner ein Regalboden oder ein Kasten.

    <ordner>/<name>/*.jpg        ein Regalboden
    <ordner>/<name>/B1/*.jpg     ein Kasten; B1 ist der oberste Boden
    <ordner>/<name>/B2/*.jpg

Alles wird geprüft, bevor irgendetwas geschrieben wird.
"""
import re
from dataclasses import dataclass
from pathlib import Path

import kolophon_contracts as vertrag
from kolophon_core.schwellen import Grenzen
from kolophon_pipeline import ids

from . import fotos
from .fehler import Abgelehnt

_BODEN = re.compile(r"B([1-9][0-9]{0,2})")


@dataclass(frozen=True)
class Foto:
    pfad: Path
    boden: int  # im Ordner, ab 1
    original: str  # SHA-256 der Datei, wie sie vorliegt
    endung: str


@dataclass(frozen=True)
class Ordner:
    """Wird zu einer Aufnahme."""

    name: str
    art: str  # "regalfoto" oder "kasten"
    fotos: tuple[Foto, ...]


def _reihenfolge(pfad: Path) -> list:
    """Nach Name, Zahlen darin als Zahlen: foto2 vor foto10."""
    return [int(t) if t.isdigit() else t.casefold() for t in re.split(r"([0-9]+)", pfad.name)]


def _inhalt(ordner: Path, fehler: list[str]) -> tuple[list[Path], list[Path]]:
    """Unterordner und Dateien; Verstecktes zählt nicht, Verknüpfungen sind ein Fehler."""
    sichtbar = sorted((p for p in ordner.iterdir() if not p.name.startswith(".")), key=_reihenfolge)
    fehler += [f"{p}: eine Verknüpfung. Bitte die Datei oder den Ordner selbst hineinlegen."
               for p in sichtbar if p.is_symlink()]
    sichtbar = [p for p in sichtbar if not p.is_symlink()]
    return [p for p in sichtbar if p.is_dir()], [p for p in sichtbar if not p.is_dir()]


def _foto(pfad: Path, boden: int, grenzen: Grenzen, fehler: list[str]) -> Foto | None:
    daten = pfad.read_bytes()
    endung = fotos.art(daten)
    if fotos.ist_heic(daten):
        fehler.append(f"{pfad}: HEIC wird nicht unterstützt. In der Kamera das Format JPEG einstellen "
                      "oder die Datei nach JPEG umwandeln.")
    elif endung is None:
        fehler.append(f"{pfad}: kein JPEG, PNG oder WebP. Andere Dateien gehören nicht in den Ordner.")
    elif (flaeche := fotos.pixel(daten)) is None:
        fehler.append(f"{pfad}: Das Bild lässt sich nicht lesen.")
    elif flaeche > grenzen.bild_pixel:
        fehler.append(f"{pfad}: mehr als {grenzen.bild_pixel // 1_000_000} Megapixel, "
                      "bitte verkleinern (config/grenzen.toml).")
    else:
        return Foto(pfad, boden, ids.sha256(daten), endung)
    return None


def _boeden(ordner: Path, fehler: list[str]) -> tuple[str, list[tuple[int, list[Path]]]]:
    """Art der Aufnahme und je Boden seine Dateien."""
    unterordner, dateien = _inhalt(ordner, fehler)
    if not unterordner:
        if not dateien:
            fehler.append(f"{ordner}: keine Fotos darin.")
        return "regalfoto", [(1, dateien)]
    if dateien:
        fehler.append(f"{ordner}: entweder Fotos (ein Regalboden) oder Ordner B1, B2, … (ein Kasten), "
                      "nicht beides.")
    nummern = {}
    for unter in unterordner:
        if treffer := _BODEN.fullmatch(unter.name):
            nummern[int(treffer[1])] = unter
        else:
            fehler.append(f"{unter}: Die Böden eines Kastens heißen B1, B2, … von oben nach unten.")
    if len(nummern) == len(unterordner) and sorted(nummern) != list(range(1, len(nummern) + 1)):
        fehler.append(f"{ordner}: Die Böden eines Kastens sind von B1 an ohne Lücke nummeriert.")
    boeden = []
    for nummer in sorted(nummern):
        tiefer, eigene = _inhalt(nummern[nummer], fehler)
        if tiefer or not eigene:
            fehler.append(f"{nummern[nummer]}: Hier gehören nur Fotos hinein, mindestens eines.")
        boeden.append((nummer, eigene))
    return "kasten", boeden


def lies(wurzel: Path, grenzen: Grenzen) -> list[Ordner]:
    if not wurzel.is_dir():
        raise Abgelehnt(f"{wurzel} ist kein Ordner.")
    fehler: list[str] = []
    unterordner, lose = _inhalt(wurzel, fehler)
    fehler += [f"{p}: Fotos gehören in einen Unterordner je Regalboden oder Kasten." for p in lose]
    ergebnis = []
    for ordner in unterordner:
        if not vertrag.ist_gueltig("gemeinsam/Code", ordner.name):
            fehler.append(f"{ordner}: Der Name ist die Kennung des Kastens: 1 bis 32 Zeichen aus "
                          "A-Z, a-z, 0-9, - und _, ohne Umlaute und Leerzeichen.")
            continue
        art, boeden = _boeden(ordner, fehler)
        eigene = [_foto(pfad, nummer, grenzen, fehler) for nummer, pfade in boeden for pfad in pfade]
        if len(eigene) > grenzen.bilder_je_aufnahme:
            fehler.append(f"{ordner}: mehr als {grenzen.bilder_je_aufnahme} Fotos.")
        ergebnis.append(Ordner(ordner.name, art, tuple(f for f in eigene if f)))
    gesehen: dict[str, Path] = {}
    for foto in (f for o in ergebnis for f in o.fotos):
        if foto.original in gesehen:
            fehler.append(f"Dasselbe Foto liegt zweimal da: {gesehen[foto.original]} und {foto.pfad}.")
        gesehen[foto.original] = foto.pfad
    if not fehler and not ergebnis:
        fehler.append(f"{wurzel}: keine Fotos. Je Regalboden oder Kasten ein Unterordner.")
    if fehler:
        raise Abgelehnt(*fehler)
    return ergebnis
