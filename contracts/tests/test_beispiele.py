"""Jedes Schema hat gültige und ungültige Beispiele, und sie verhalten sich so."""

import json
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

import kolophon_contracts as vertrag

BEISPIELE = Path(__file__).resolve().parents[1] / "beispiele"


def dateien(art: str) -> list[Path]:
    return sorted((BEISPIELE / art).rglob("*.json"))


def schemaname(datei: Path) -> str:
    """beispiele/gueltig/ki/ruecken_lesen--leer.json gehört zu ki/ruecken_lesen."""
    teile = datei.relative_to(BEISPIELE).parts[1:]
    return "/".join([*teile[:-1], teile[-1].removesuffix(".json").split("--")[0]])


def koerper_der_api() -> set[str]:
    """Alle Schemas, die openapi.yaml als Körper einer Anfrage oder Antwort nennt."""
    namen = set()

    def suche(knoten):
        if isinstance(knoten, dict):
            ziel = knoten.get("$ref", "")
            if ziel.startswith("./schema.json#/$defs/"):
                namen.add("api/" + ziel.rsplit("/", 1)[1])
            for wert in knoten.values():
                suche(wert)
        elif isinstance(knoten, list):
            for wert in knoten:
                suche(wert)

    suche(yaml.safe_load((vertrag.WURZEL / "api/openapi.yaml").read_text(encoding="utf-8")))
    return namen


def alle_schemas() -> list[str]:
    dateischemas = [
        f"{gruppe}/{pfad.name.removesuffix('.schema.json')}"
        for gruppe in ("ablage", "ereignisse", "ki")
        for pfad in (vertrag.WURZEL / gruppe).glob("*.schema.json")
    ]
    tabellen = [f"tabellen/{name}" for name in vertrag.tabellen()]
    return sorted({*dateischemas, *tabellen, *koerper_der_api(), "tabelle", "gemeinsam/Standort"})


@pytest.mark.parametrize("name", alle_schemas())
def test_schema_ist_selbst_gueltig(name):
    Draft202012Validator.check_schema(vertrag.schema(name))


@pytest.mark.parametrize("art", ["gueltig", "ungueltig"])
@pytest.mark.parametrize("name", alle_schemas())
def test_jedes_schema_hat_ein_beispiel(name, art):
    assert [d for d in dateien(art) if schemaname(d) == name], f"kein {art}es Beispiel für {name}"


@pytest.mark.parametrize("datei", dateien("gueltig"), ids=lambda d: str(d.relative_to(BEISPIELE)))
def test_gueltiges_beispiel_passt(datei):
    vertrag.pruefe(schemaname(datei), json.loads(datei.read_text(encoding="utf-8")))


@pytest.mark.parametrize("datei", dateien("ungueltig"), ids=lambda d: str(d.relative_to(BEISPIELE)))
def test_ungueltiges_beispiel_wird_abgelehnt(datei):
    assert not vertrag.ist_gueltig(schemaname(datei), json.loads(datei.read_text(encoding="utf-8")))


def test_beispiele_werden_gefunden():
    assert dateien("gueltig") and dateien("ungueltig")
