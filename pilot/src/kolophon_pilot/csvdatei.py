"""Die CSV je Boden. Was von Hand darin steht, wird nie überschrieben.

Neben jeder CSV liegt, was vorausgefüllt war (`.stand.json`). Daran zeigt sich, was von Hand kam
und ob der letzte Lauf noch dasselbe liefert. Passt eine ausgefüllte Datei nicht mehr, kommt sie
unverändert nach `veraltet/`, und die neue übernimmt die Kreuze der unveränderten Bücher.
"""
import csv
import json
from pathlib import Path

from . import tabellendatei
from .vorlage import Boden

KREUZE = ("richtig", "falsch", "erfunden", "übersehen", "nicht_werten")
_HAND = (*KREUZE, "richtiger_titel")
_VORAB = ("nr", "gelesener_autor", "gelesener_titel", "bestimmter_autor", "bestimmter_titel",
          "sprache", "exemplar")
SPALTEN = (*_VORAB[:-1], *_HAND, _VORAB[-1])
ZURUECKGEHALTEN = "zurueckgehalten"
_ENDUNGEN = (".csv", ".html", ".stand.json")


def datei(pilot: Path, name: str, zurueck: bool) -> Path:
    return pilot / "vorlage" / (ZURUECKGEHALTEN if zurueck else "") / f"{name}.csv"


def _wert(wert: str | None) -> str:
    """Ohne das, was ein Tabellenprogramm beim Speichern ändern darf."""
    return " ".join((wert or "").split()).lstrip("' ")


def _vorab(zeile: dict, spalten: tuple = _VORAB) -> tuple:
    return tuple(_wert(zeile.get(s)) for s in spalten)


def _von_hand(da: list[dict], stand: list[dict]) -> bool:
    """Ein Kreuz oder Titel, eine eigene oder gelöschte Zeile, eine geänderte Zelle."""
    je = {z["exemplar"]: z for z in stand}
    if len(da) != len(stand) or any(z.get("exemplar") not in je for z in da):
        return True
    return any(any((z.get(s) or "").strip() for s in _HAND) or _vorab(z) != _vorab(je[z["exemplar"]])
               for z in da)


def _uebernimm(da: list[dict], stand: list[dict], neu: list[dict]) -> list[dict]:
    """Die neuen Zeilen mit dem, was von Hand bei unveränderten Büchern steht."""
    bisher = {z["exemplar"]: z for z in da if z.get("exemplar")}
    frueher = {z["exemplar"]: z for z in stand}
    ohne_nr = _VORAB[1:]
    zeilen = []
    for z in neu:
        kennung = z["exemplar"]
        if kennung in bisher and kennung in frueher and _vorab(frueher[kennung], ohne_nr) == _vorab(z, ohne_nr):
            z = {**z, **{s: bisher[kennung].get(s, "") for s in (*_HAND, "sprache")}}
        zeilen.append(z)
    # Eigene Zeilen (übersehen) bleiben; sind es andere Bücher, ist neu zu entscheiden
    andere = set(frueher) != {z["exemplar"] for z in neu}
    for z in da:
        if not z.get("exemplar"):
            eigene = {s: z.get(s, "") for s in SPALTEN}
            zeilen.append({**eigene, **({s: "" for s in KREUZE} if andere else {})})
    return zeilen


def _schreibe(ziel: Path, zeilen: list[dict], vorab: list[dict]) -> None:
    ziel.parent.mkdir(parents=True, exist_ok=True)
    with ziel.open("w", encoding="utf-8-sig", newline="") as offen:
        schreiber = csv.DictWriter(offen, SPALTEN, delimiter=";", restval="", quoting=csv.QUOTE_ALL)
        schreiber.writeheader()
        schreiber.writerows(zeilen)
    ziel.with_suffix(".stand.json").write_text(
        json.dumps(vorab, ensure_ascii=False, indent=1), encoding="utf-8")


def verschiebe(quelle: Path, pilot: Path) -> Path:
    """CSV, Seite und Stand unverändert nach `veraltet/`; liefert den neuen Ort der CSV."""
    ordner = pilot / "veraltet" / (ZURUECKGEHALTEN if quelle.parent.name == ZURUECKGEHALTEN else "")
    ordner.mkdir(parents=True, exist_ok=True)
    nummer = 1
    while any((ordner / f"{quelle.stem}-{nummer}{e}").exists() for e in _ENDUNGEN):
        nummer += 1
    for endung in _ENDUNGEN:
        if (alt := quelle.with_suffix(endung)).exists():
            alt.rename(ordner / f"{quelle.stem}-{nummer}{endung}")
    return ordner / f"{quelle.stem}-{nummer}.csv"


def schreibe(ziel: Path, boden: Boden, pilot: Path) -> tuple[str, Path | None]:
    """"neu", "bleibt" oder "veraltet"; bei "veraltet" dazu, wohin die ausgefüllte Datei kam."""
    neu = [{n: tabellendatei.entschaerft(w) for n, w in b.zeile.items()} for b in boden.buecher]
    if not ziel.exists():
        _schreibe(ziel, neu, neu)
        return "neu", None
    da = tabellendatei.lies(ziel)
    merk = ziel.with_suffix(".stand.json")
    stand = (json.loads(merk.read_text(encoding="utf-8")) if merk.exists()
             else [z for z in da if z.get("exemplar")])
    if not _von_hand(da, stand):
        _schreibe(ziel, neu, neu)
        return "neu", None
    if [_vorab(z) for z in stand] == [_vorab(z) for z in neu]:
        return "bleibt", None
    alt = verschiebe(ziel, pilot)
    _schreibe(ziel, _uebernimm(da, stand, neu), neu)
    return "veraltet", alt


def raeume_auf(pilot: Path, boeden: set[str], wartet: set[str]) -> list[tuple[str, Path]]:
    """Vorlagen zu Böden, die es nicht mehr gibt, aus dem Ordner; je Boden sein neuer Ort."""
    fort = []
    for quelle in sorted((pilot / "vorlage").rglob("*.csv")):
        name = quelle.stem
        # Nur selbst Geschriebenes; von einem wartenden Kasten ist noch nichts entschieden
        if (name not in boeden and name.split(".")[0] not in wartet
                and quelle.with_suffix(".stand.json").exists()):
            fort.append((name, verschiebe(quelle, pilot)))
    return fort
