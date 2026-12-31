"""Je Kennzahl eine SQL-Abfrage: die Rechnung schnell in SQLite, dieselbe gegen Spark."""
import uuid
from datetime import UTC, datetime

import pytest
from kolophon_lokal.pytest_fixtures import kolophon_umgebung, spark  # noqa: F401

from hilfen import Speicher
from kolophon_pipeline import kennzahlen
from kolophon_pipeline.speicher_spark import SparkSpeicher
from kolophon_pipeline.tabellen import Tabellen

T = datetime(2030, 1, 1, tzinfo=UTC)


def _verkauf(exemplar, kasten, status, gruppe="unbekannt", angenommen=None):
    return {"exemplar": exemplar, "autoren": [], "kasten": kasten, "bilder": [], "status": status,
            "begruendung": "x", "isbn_aus_scan": False, "gruppe": gruppe,
            "zurueckgehalten": False, "angenommen": angenommen}


def _grund(exemplar, art, entscheidung=None, ausloeser="a"):
    return {"exemplar": exemplar, "quelle": "ki", "ausloeser": ausloeser, "art_des_werts": art,
            "zeitpunkt": T, "entscheidung": entscheidung, "autoren": [], "kasten": "K01"}


def _exemplar(exemplar, erkennung, bestaetigt=False, status="offen", ausgabe=None):
    return {"exemplar": exemplar, "buchruecken": [], "erkennung": erkennung,
            "bestaetigt": bestaetigt, "status": status, "merkmale": [], "ausgabe": ausgabe}


def _ausgabe(ausgabe, sprache):
    return {"ausgabe": ausgabe, "autoren": [], "uebersetzer": [], "illustratoren": [],
            "themen": [], "orte": [], "quelle": "hand", "sprache": sprache}


def _antwort(nummer, kosten):
    return {"ki_antwort": str(nummer), "aufgabe": "seite_lesen", "eingabe": str(nummer),
            "modell": "m", "prompt_version": "1", "versuch": 1, "zeitpunkt": T, "gueltig": True,
            "kosten_usd": kosten}


ZEILEN = {
    "verkauf": [
        _verkauf("e1", "K01", "verkaufen", "sachbuch", True),
        _verkauf("e2", "K01", "verkaufen", "sachbuch", False),
        _verkauf("e3", "K01", "abgegeben", "belletristik", True),
        _verkauf("e4", "K02", "zurueckgehalten"),
        _verkauf("e5", "K02", "entnommen"),
        _verkauf("e6", "K03", "abgegeben", "belletristik"),
    ],
    "besondere": [
        _grund("e4", "selten"), _grund("e4", "selten", ausloeser="b"),
        _grund("e4", "historisch", ausloeser="c"), _grund("e5", "selten", "behalten"),
        _grund("e2", "geld", "doch_verkaufen"),
    ],
    "exemplare": [
        _exemplar("e1", "sicher", ausgabe="a1"), _exemplar("e2", "unsicher", ausgabe="a2"),
        _exemplar("e3", "unsicher", status="abgegeben", ausgabe="a3"),
        _exemplar("e4", "unlesbar"), _exemplar("e5", "unsicher", bestaetigt=True, ausgabe="a1"),
    ],
    "ausgaben": [_ausgabe("a1", "de"), _ausgabe("a2", "ru"), _ausgabe("a3", None),
                 _ausgabe("a4", "es")],  # zu a4 gibt es kein Exemplar
    "ki_antworten": [_antwort(1, 0.1), _antwort(2, 0.2), _antwort(3, None)],
}

SOLL = {
    "uebrig_je_kasten": {"K01": 2, "K02": 1},
    "je_schritt": {"erfasst": 6, "verkaufen": 2, "abgegeben": 2, "zurueckgehalten": 1,
                   "entnommen": 1},
    "ankauf_gescannt": {"sachbuch": 2, "belletristik": 1},
    "ankauf_angenommen": {"sachbuch": 1, "belletristik": 1},
    "besondere": {"selten": 2, "historisch": 1, "geld": 1},
    "besondere_offen": {"selten": 1, "historisch": 1, "geld": 0},
    "offene_pruefungen": {"gesamt": 2},
    "ki_kosten_usd": {"gesamt": 0.3},
    "trefferquote": {"de": None, "ru": None},
}


def _rechnen(tabellen: Tabellen) -> dict:
    ergebnis: dict = {}
    for z in kennzahlen.rechnen(tabellen):
        je = ergebnis.setdefault(z["kennzahl"], {})
        assert z["gruppe"] not in je, z
        je[z["gruppe"]] = z["wert"]
    return ergebnis


def _fuellen(tabellen: Tabellen) -> None:
    for name, zeilen in ZEILEN.items():
        tabellen.anhaengen(name, zeilen)


def test_jede_kennzahl_hat_ihre_abfrage():
    assert set(SOLL) == set(kennzahlen.NAMEN)
    assert all(kennzahlen.abfrage(n).lstrip().startswith("--") for n in kennzahlen.NAMEN)


def test_die_rechnung():
    tabellen = Tabellen(Speicher(), "probe")
    assert _rechnen(tabellen) == {}
    _fuellen(tabellen)
    assert _rechnen(tabellen) == SOLL


def test_kosten_ohne_eine_einzige_angabe_sind_null():
    tabellen = Tabellen(Speicher(), "probe")
    tabellen.anhaengen("ki_antworten", [_antwort(1, None), _antwort(2, None)])
    assert _rechnen(tabellen)["ki_kosten_usd"] == {"gesamt": 0.0}


@pytest.mark.dienste
def test_die_abfragen_in_spark(spark, kolophon_umgebung):  # noqa: F811
    schema = f"t_{uuid.uuid4().hex[:10]}"
    tabellen = Tabellen(SparkSpeicher(spark, kolophon_umgebung.katalog), schema)
    try:
        tabellen.anlegen()
        assert _rechnen(tabellen) == {}
        _fuellen(tabellen)
        assert _rechnen(tabellen) == SOLL
    finally:
        ziel = f"{kolophon_umgebung.katalog}.{schema}"
        for zeile in spark.sql(f"SHOW TABLES IN {ziel}").collect():
            if not zeile.isTemporary:
                spark.sql(f"DROP TABLE {ziel}.{zeile.tableName}").collect()
        spark.sql(f"DROP SCHEMA {ziel}").collect()
