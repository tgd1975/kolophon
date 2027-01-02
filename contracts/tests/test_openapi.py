"""Die API-Beschreibung ist gültiges OpenAPI 3.1 und enthält alle Aufrufe."""

import pytest
import yaml
from openapi_spec_validator import validate

import kolophon_contracts as vertrag

PFAD = vertrag.WURZEL / "api/openapi.yaml"
IMMER = {"401": "NichtAngemeldet", "429": "ZuViele", "500": "Intern", "503": "NichtBereit"}
BILDTYPEN = ("image/jpeg", "image/png", "image/webp")
AUFNAHME = ("aufnahme", "path", True, None)
LIMIT = ("limit", "query", False, 100)
SEITE = [("since", "query", False, 0), LIMIT]
VERKAUF = {"404": "NichtVerfuegbar"}

# je Aufruf: Parameter als (Name, Ort, Pflicht, Vorgabe), Anfragekörper, Antworten neben IMMER
SOLL = {
    ("get", "/v1/info"): ([], None, {"200": "Info"}),
    ("post", "/v1/captures"): ([], "AufnahmeAnlegen", {
        "200": "AufnahmeStand", "201": "AufnahmeStand", "403": "GeraetFalsch", "404": "NichtGefunden",
        "409": "Konflikt", "413": "ZuGross", "422": "Ungueltig",
    }),
    ("get", "/v1/captures/{aufnahme}"): ([AUFNAHME], None, {"200": "AufnahmeStand", "404": "NichtGefunden"}),
    ("put", "/v1/captures/{aufnahme}/bilder/{bild}"): (
        [AUFNAHME, ("bild", "path", True, None), ("X-Kolophon-SHA256", "header", True, None)],
        BILDTYPEN,
        {
            "200": "BildStand", "201": "BildStand", "404": "NichtGefunden", "409": "Konflikt", "413": "ZuGross",
            "415": "TypNichtUnterstuetzt", "422": "BildAbgelehnt",
        },
    ),
    ("post", "/v1/captures/{aufnahme}/abschluss"): ([AUFNAHME], "AufnahmeAbschluss", {
        "200": "AufnahmeStand", "404": "NichtGefunden", "409": "Konflikt", "413": "ZuGross", "422": "Ungueltig",
    }),
    ("get", "/v1/results"): (SEITE, None, {"200": "Rueckmeldungen", "422": "Ungueltig"}),
    ("get", "/v1/changes"): (SEITE, None, {"200": "Aenderungen", "422": "Ungueltig"}),
    ("post", "/v1/events"): ([], "EreignisStapel", {"200": "EreignisAntwort", "413": "ZuGross", "422": "Ungueltig"}),
    ("get", "/v1/images/{hash}"): (
        [("hash", "path", True, None), ("groesse", "query", False, "gross")],
        None,
        {"200": BILDTYPEN, "404": "NichtGefunden"},
    ),
    ("get", "/v1/shelves"): ([], None, {"200": "Regale"}),
    ("get", "/v1/verkauf/vorschlaege"): (
        [("ab", "query", False, None), LIMIT],
        None,
        VERKAUF | {"200": "VerkaufsVorschlaege", "422": "Ungueltig"},
    ),
    ("get", "/v1/verkauf/listen"): ([], None, VERKAUF | {"200": "IsbnListen"}),
    ("get", "/v1/verkauf/besondere"): ([], None, VERKAUF | {"200": "Besondere"}),
    ("get", "/v1/verkauf/kennzahlen"): ([], None, VERKAUF | {"200": "Kennzahlen"}),
}
AUFRUFE = set(SOLL)

# Codes, die das Beispiel der jeweiligen Fehlerantwort nennen darf
CODES = {
    "NichtAngemeldet": {"nicht_angemeldet"},
    "GeraetFalsch": {"geraet_falsch"},
    "NichtGefunden": {"nicht_gefunden"},
    "NichtVerfuegbar": {"nicht_verfuegbar"},
    "Konflikt": {"konflikt", "unvollstaendig"},
    "ZuGross": {"zu_gross"},
    "TypNichtUnterstuetzt": {"typ_nicht_unterstuetzt"},
    "BildAbgelehnt": {"pruefsumme_falsch", "ortsdaten_enthalten"},
    "Ungueltig": {"anfrage_ungueltig", "zeit_falsch"},
    "NichtBereit": {"nicht_bereit"},
    "ZuViele": {"zu_viele_anfragen"},
    "Intern": {"intern"},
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


def kurz(koerper: dict):
    """Name der Antwort oder des Schemas, bei Dateien die Inhaltstypen."""
    if "$ref" in koerper:
        return koerper["$ref"].rsplit("/", 1)[1]
    json_inhalt = koerper["content"].get("application/json")
    return json_inhalt["schema"]["$ref"].rsplit("/", 1)[1] if json_inhalt else tuple(koerper["content"])


@pytest.mark.parametrize(("methode", "pfad"), SOLL, ids=[f"{m} {p}" for m, p in SOLL])
def test_aufruf(methode, pfad):
    spec = beschreibung()
    eintrag = spec["paths"][pfad]
    aufruf = eintrag[methode]
    parameter = []
    for p in eintrag.get("parameters", []) + aufruf.get("parameters", []):
        if "$ref" in p:
            p = spec["components"]["parameters"][p["$ref"].rsplit("/", 1)[1]]
        parameter.append((p["name"], p["in"], p.get("required", False), p["schema"].get("default")))
    soll_parameter, soll_anfrage, soll_antworten = SOLL[methode, pfad]
    assert parameter == soll_parameter
    anfrage = aufruf.get("requestBody")
    assert (kurz(anfrage) if anfrage else None) == soll_anfrage
    assert anfrage is None or anfrage["required"] is True
    assert {status: kurz(antwort) for status, antwort in aufruf["responses"].items()} == IMMER | soll_antworten


def test_kein_aufruf_hebt_die_anmeldung_auf():
    for pfad, eintrag in beschreibung()["paths"].items():
        for methode, aufruf in eintrag.items():
            if methode != "parameters":
                assert "security" not in aufruf, f"{methode} {pfad}"


def test_beispiel_nennt_den_code_seiner_antwort():
    antworten = beschreibung()["components"]["responses"]
    assert set(antworten) == set(CODES)
    for name, antwort in antworten.items():
        assert antwort["content"]["application/json"]["example"]["fehler"]["code"] in CODES[name], name
