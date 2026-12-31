"""Ein Client, der jede Antwort gegen die OpenAPI-Beschreibung des Vertrags prüft."""
import re
from functools import cache

import kolophon_contracts as vertrag
import yaml
from fastapi.testclient import TestClient

KOPF = "X-Kolophon-Geraet"
METHODEN = ("get", "put", "post", "delete", "patch")


@cache
def beschreibung():
    return yaml.safe_load((vertrag.WURZEL / "api" / "openapi.yaml").read_text(encoding="utf-8"))


def aufrufe():
    """(Methode, Pfadmuster) jedes Aufrufs des Vertrags."""
    return sorted(
        (methode.upper(), pfad)
        for pfad, eintrag in beschreibung()["paths"].items()
        for methode in eintrag if methode in METHODEN
    )


def _muster(pfad):
    for vorlage in beschreibung()["paths"]:
        if re.fullmatch(re.sub(r"\{[^}]+\}", "[^/]+", vorlage), pfad):
            return vorlage
    return None


def _aufgeloest(eintrag):
    while "$ref" in eintrag:
        ziel = beschreibung()
        for teil in eintrag["$ref"].removeprefix("#/").split("/"):
            ziel = ziel[teil]
        eintrag = ziel
    return eintrag


def pruefe_fehler(antwort):
    assert antwort.headers["content-type"].startswith("application/json"), antwort.headers
    koerper = antwort.json()
    vertrag.pruefe("api/Fehler", koerper)
    assert set(koerper) == {"fehler"} and set(koerper["fehler"]) == {"code", "meldung", "details"}
    return koerper["fehler"]


def pruefe_antwort(methode, pfad, antwort):
    vorlage = _muster(pfad.split("?")[0])
    eintrag = beschreibung()["paths"].get(vorlage, {}).get(methode.lower())
    if eintrag is None:
        assert antwort.status_code in (404, 405), (methode, pfad, antwort.status_code)
        pruefe_fehler(antwort)
        return
    erlaubt = eintrag["responses"]
    assert str(antwort.status_code) in erlaubt, (methode, pfad, antwort.status_code, antwort.text)
    beschrieben = _aufgeloest(erlaubt[str(antwort.status_code)])
    typ = antwort.headers["content-type"].split(";")[0]
    assert typ in beschrieben["content"], (methode, pfad, typ)
    for name, kopf in beschrieben.get("headers", {}).items():
        assert antwort.headers[name] == kopf["schema"]["const"]
    if antwort.status_code >= 400:
        pruefe_fehler(antwort)
    elif typ == "application/json":
        verweis = beschrieben["content"][typ]["schema"]["$ref"]
        vertrag.pruefe("api/" + verweis.rsplit("/", 1)[1], antwort.json())


class Api:
    def __init__(self, app, schluessel=None):
        self.client = TestClient(app, raise_server_exceptions=False)
        self.schluessel = schluessel

    def __call__(self, methode, pfad, *, schluessel=..., headers=None, **mehr):
        kopf = dict(headers or {})
        schluessel = self.schluessel if schluessel is ... else schluessel
        if schluessel is not None:
            kopf[KOPF] = schluessel
        antwort = self.client.request(methode, pfad, headers=kopf, **mehr)
        pruefe_antwort(methode, pfad, antwort)
        return antwort

    def get(self, pfad, **mehr):
        return self("GET", pfad, **mehr)

    def post(self, pfad, **mehr):
        return self("POST", pfad, **mehr)

    def put(self, pfad, **mehr):
        return self("PUT", pfad, **mehr)
