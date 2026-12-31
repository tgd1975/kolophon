"""Schemas von Kolophon laden und prüfen.

Namen der Schemas:

    api/<Name>          Körper der API, $defs in api/schema.json
    ereignisse/ereignis ein Ereignis
    ki/<Aufgabe>        Antwort des Modells, in sich geschlossen
    ablage/<Name>       Dateien zwischen Server und Pipeline
    tabellen/<Tabelle>  eine Zeile, aus der Tabellendefinition abgeleitet
    tabelle             Aufbau einer Tabellendefinition
    gemeinsam/<Name>    gemeinsame Typen

Die Muster enden mit `$`, weil auch Go (Synology-Plugin) die Dateien liest. In Python trifft `$`
auch vor einem abschließenden Zeilenumbruch; validator(), pruefe() und ist_gueltig() lehnen ihn
ab. Wer das Schema aus schema() selbst prüft, muss das auch tun.
"""

import json
from functools import cache
from pathlib import Path

from jsonschema import Draft202012Validator, ValidationError, validators
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

__all__ = ["WURZEL", "ist_gueltig", "pruefe", "schema", "tabelle", "tabellen", "validator"]

_HIER = Path(__file__).resolve().parent
_QUELLE = _HIER.parents[1]
# Im Quellbaum liegen die Schemas neben src/, im gebauten Paket unter daten/.
WURZEL = _QUELLE if (_QUELLE / "tabellen").is_dir() else _HIER / "daten"
_BASIS = "https://kolophon.invalid/"

_SAMMLUNGEN = {"api": "api/schema.json", "gemeinsam": "gemeinsam.schema.json"}
_DATEIEN = {"ereignisse": "ereignisse", "ki": "ki", "ablage": "ablage"}

_GANZ = {"INT": 31, "BIGINT": 63}


def _lies(pfad: str) -> dict:
    return json.loads((WURZEL / pfad).read_text(encoding="utf-8"))


def _muster(validator, muster: str, wert: object, schema: dict):
    yield from Draft202012Validator.VALIDATORS["pattern"](validator, muster, wert, schema)
    if isinstance(wert, str) and muster.endswith("$") and wert.endswith("\n"):
        yield ValidationError(f"{wert!r} endet mit einem Zeilenumbruch")


_Streng = validators.extend(Draft202012Validator, {"pattern": _muster})


def _ohne_dialekt(inhalt: dict) -> dict:
    # Mit $schema wechselt jsonschema beim Verweis zurück zum eigenen Validator.
    return {schluessel: wert for schluessel, wert in inhalt.items() if schluessel != "$schema"}


@cache
def _aus_datei(uri: str) -> Resource:
    inhalt = _ohne_dialekt(_lies(uri.removeprefix(_BASIS)))
    return Resource.from_contents(inhalt, default_specification=DRAFT202012)


@cache
def _register() -> Registry:
    """Alle Dateien vorab gelesen und durchsucht. Sonst durchsucht jede Prüfung sie neu."""
    pfade = [*_SAMMLUNGEN.values()] + [
        f"{ordner}/{datei.name}"
        for ordner in _DATEIEN.values()
        for datei in sorted((WURZEL / ordner).glob("*.schema.json"))
    ]
    dateien = ((_BASIS + pfad, _aus_datei(_BASIS + pfad)) for pfad in pfade)
    return Registry(retrieve=_aus_datei).with_resources(dateien).crawl()


@cache
def _tabellen() -> dict[str, dict]:
    pfade = sorted((WURZEL / "tabellen").glob("*.json"))
    return {p.stem: _lies(f"tabellen/{p.name}") for p in pfade if not p.name.endswith(".schema.json")}


def tabellen() -> list[str]:
    """Namen aller Tabellen, alphabetisch."""
    return list(_tabellen())


def tabelle(name: str) -> dict:
    """Definition einer Tabelle: schicht, schluessel, anhaengen, spalten."""
    return json.loads(json.dumps(_tabellen()[name]))


def _spaltentyp(typ: str) -> dict:
    if typ in _GANZ:
        grenze = 2 ** _GANZ[typ]
        return {"type": "integer", "minimum": -grenze, "maximum": grenze - 1}
    if typ == "TIMESTAMP":
        return {"type": "string", "pattern": _lies("gemeinsam.schema.json")["$defs"]["Zeit"]["pattern"]}
    if typ == "ARRAY<STRING>":
        return {"type": "array", "items": {"type": "string"}}
    return {"type": {"STRING": "string", "BOOLEAN": "boolean", "DOUBLE": "number"}[typ]}


def _zeilenschema(name: str) -> dict:
    spalten = _tabellen()[name]["spalten"]
    eigenschaften = {}
    for spalte in spalten:
        art = _spaltentyp(spalte["typ"])
        eigenschaften[spalte["name"]] = art if spalte["pflicht"] else {"anyOf": [art, {"type": "null"}]}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "additionalProperties": False,
        "required": [s["name"] for s in spalten if s["pflicht"]],
        "properties": eigenschaften,
    }


def schema(name: str) -> dict:
    """Das Schema zum Namen. Bei Typen aus einer Sammlung ein Verweis darauf."""
    if name == "tabelle":
        return _lies("tabellen/tabelle.schema.json")
    gruppe, _, rest = name.partition("/")
    if gruppe == "tabellen" and rest in _tabellen():
        return _zeilenschema(rest)
    if gruppe in _SAMMLUNGEN and rest in _lies(_SAMMLUNGEN[gruppe])["$defs"]:
        return {"$ref": f"{_BASIS}{_SAMMLUNGEN[gruppe]}#/$defs/{rest}"}
    if gruppe in _DATEIEN:
        datei = f"{_DATEIEN[gruppe]}/{rest}.schema.json"
        if (WURZEL / datei).is_file():
            return _lies(datei)
    raise KeyError(name)


@cache
def validator(name: str) -> Draft202012Validator:
    """Je Name ein Prüfer. Er ändert sich nie und wird wiederverwendet."""
    inhalt = schema(name)
    gruppe, _, rest = name.partition("/")
    if gruppe in _DATEIEN:
        # über die Adresse der Datei, damit relative Verweise stimmen
        inhalt = {"$ref": f"{_BASIS}{_DATEIEN[gruppe]}/{rest}.schema.json"}
    return _Streng(_ohne_dialekt(inhalt), registry=_register())


def pruefe(name: str, daten: object) -> None:
    """Wirft jsonschema.ValidationError, wenn die Daten nicht zum Schema passen.

    Der Fehler enthält die geprüften Daten: weder protokollieren noch zurückschicken.
    """
    validator(name).validate(daten)


def ist_gueltig(name: str, daten: object) -> bool:
    return validator(name).is_valid(daten)
