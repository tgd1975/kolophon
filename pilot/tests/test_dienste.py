"""Derselbe Weg, wie ihn der Besitzer geht: gegen Spark, Delta und Unity Catalog der Testumgebung.

    uv run --directory pilot pytest -m dienste

Nur Modell und Kataloge sind nachgestellt. Die Sammlung ist eigens angelegt und wird weggeräumt.
"""
import csv
import json
import uuid

import pytest
from kolophon_lokal.pytest_fixtures import kolophon_umgebung, spark  # noqa: F401

import nachgestellt
from conftest import WURZEL
from kolophon_pilot import auswerten, cli
from kolophon_pipeline import cli as pipeline_cli
from kolophon_pipeline import konfiguration
from kolophon_pipeline.ablage import OrdnerAblage, schema_name
from kolophon_pipeline.kataloge import netz

pytestmark = pytest.mark.dienste


@pytest.fixture
def sammlung(spark, kolophon_umgebung):  # noqa: F811
    name = f"t-{uuid.uuid4().hex[:10]}"
    yield name
    schema = f"{kolophon_umgebung.katalog}.{schema_name(name)}"
    for zeile in spark.sql(f"SHOW TABLES IN {schema}").collect():
        if not zeile.isTemporary:
            spark.sql(f"DROP TABLE {schema}.{zeile.tableName}").collect()
    spark.sql(f"DROP SCHEMA {schema}").collect()


def test_einlesen_vorlage_auswerten_in_der_lokalen_umgebung(
        tmp_path, testkasten, sammlung, monkeypatch, capsys):
    ordner, kasten = testkasten
    wurzel = tmp_path / "data" / "bilder"
    konfig = konfiguration.laden(WURZEL / "config", WURZEL / "prompts")
    kataloge, aufrufe = nachgestellt.Kataloge(kasten), []

    class Modell:
        """Kennt die Bilder erst, wenn sie abgelegt sind."""

        def __init__(self, *args):
            ablage = OrdnerAblage(wurzel)
            gespeichert = []
            for name in ablage.dateien(sammlung, "eingang"):
                datei = json.loads(ablage.lesen(sammlung, f"eingang/{name}"))
                gespeichert += [ablage.lesen(sammlung, b["datei"]) for b in datei["bilder"]]
            self.echt = nachgestellt.Modell(
                [{**b, "inhalt": i} for b, i in zip(kasten, gespeichert, strict=True)], konfig)

        def frage(self, anfrage):
            aufrufe.append(anfrage)
            return self.echt.frage(anfrage)

    monkeypatch.setenv(konfig.ki["schluessel_variable"], "nur-fuer-den-test")
    monkeypatch.setattr(pipeline_cli, "Mistral", Modell)
    monkeypatch.setattr(netz, "abrufer", lambda kennung, zeitlimit: kataloge)

    def befehl(*argumente):
        return cli.main([*argumente, "--sammlung", sammlung, "--wurzel", str(wurzel)],
                        eingabe=lambda frage: "ja")

    assert befehl("einlesen", str(ordner)) == 0
    bisher = len(aufrufe)
    assert bisher
    assert befehl("einlesen", str(ordner)) == 0
    assert len(aufrufe) == bisher

    assert befehl("vorlage") == 0
    ziel = wurzel.parent / "pilot" / schema_name(sammlung)
    dateien = sorted((ziel / "vorlage").rglob("*.csv"), key=lambda d: d.name)
    assert [d.name for d in dateien] == ["K01.B1.csv", "K01.B2.csv"]
    for datei in dateien:
        zeilen = auswerten.lies(datei)
        for z in zeilen:
            z["richtig" if z["gelesener_titel"] else "übersehen"] = "x"
            z["sprache"] = z["sprache"] or "de"
        with datei.open("w", encoding="utf-8-sig", newline="") as offen:
            schreiber = csv.DictWriter(offen, list(zeilen[0]), delimiter=";")
            schreiber.writeheader()
            schreiber.writerows(zeilen)
    capsys.readouterr()
    assert befehl("auswerten", "--endgueltig") == 0
    text = capsys.readouterr().out
    buecher = {(b["boden"], r["exemplar"]) for b in kasten for r in b["ruecken"] if not r["rest"]}
    assert f"| gesamt | {len(buecher)} | {len(buecher) - 1} | 0 | 0 | 1 |" in text
