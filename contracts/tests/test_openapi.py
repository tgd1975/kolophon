"""Die API-Beschreibung ist gültiges OpenAPI 3.1 und enthält alle Aufrufe."""

import pytest
import yaml
from openapi_spec_validator import validate

import kolophon_contracts as vertrag

PFAD = vertrag.WURZEL / "api/openapi.yaml"
AUFRUFE = {
    ("get", "/v1/info"),
    ("post", "/v1/captures"),
    ("get", "/v1/captures/{aufnahme}"),
    ("put", "/v1/captures/{aufnahme}/bilder/{bild}"),
    ("post", "/v1/captures/{aufnahme}/abschluss"),
    ("get", "/v1/results"),
    ("get", "/v1/changes"),
    ("post", "/v1/events"),
    ("get", "/v1/images/{hash}"),
    ("get", "/v1/verkauf/vorschlaege"),
    ("get", "/v1/verkauf/listen"),
    ("get", "/v1/verkauf/besondere"),
    ("get", "/v1/verkauf/kennzahlen"),
}


def beschreibung() -> dict:
    return yaml.safe_load(PFAD.read_text(encoding="utf-8"))


def test_gueltiges_openapi():
    spec = beschreibung()
    assert spec["openapi"].startswith("3.1")
    validate(spec, base_uri=PFAD.as_uri())


def test_alle_aufrufe():
    ist = {
        (methode, pfad)
        for pfad, eintrag in beschreibung()["paths"].items()
        for methode in eintrag
        if methode in {"get", "post", "put", "patch", "delete"}
    }
    assert ist == AUFRUFE


def test_geraeteschluessel_in_eigenem_kopf():
    spec = beschreibung()
    verfahren = spec["components"]["securitySchemes"]["geraeteschluessel"]
    assert (verfahren["in"], verfahren["name"]) == ("header", "X-Kolophon-Geraet")
    assert spec["security"] == [{"geraeteschluessel": []}]


def test_basispfad_ist_einstellbar():
    server = beschreibung()["servers"][0]
    assert "{basispfad}" in server["url"] and "basispfad" in server["variables"]


def test_jeder_fehler_hat_das_einheitliche_format():
    spec = beschreibung()
    for eintrag in spec["paths"].values():
        for aufruf in eintrag.values():
            if not isinstance(aufruf, dict):
                continue
            for status, antwort in aufruf.get("responses", {}).items():
                if status.startswith(("4", "5")):
                    assert antwort["$ref"].startswith("#/components/responses/")
    for antwort in spec["components"]["responses"].values():
        assert antwort["content"]["application/json"]["schema"]["$ref"] == "./schema.json#/$defs/Fehler"


@pytest.mark.parametrize("name", sorted(beschreibung()["components"]["responses"]))
def test_fehlerbeispiel_passt(name):
    beispiel = beschreibung()["components"]["responses"][name]["content"]["application/json"]["example"]
    vertrag.pruefe("api/Fehler", beispiel)
