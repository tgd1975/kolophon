"""Nichts fällt still aus der Sicherung.

Wird hier ein Test rot, ist etwas dazugekommen. Die Sicherung nimmt jede Tabelle des Vertrags von
selbst mit; prüfen, ob das für die neue stimmt (oder sie begründet auslassen), dann hier eintragen.
"""
import re

import kolophon_contracts as vertrag
from kolophon_server.speicher.postgres import MIGRATIONEN

import erfunden
from kolophon_sicherung import datenbank, wiederherstellen

from conftest import PASSWORT

GESICHERT = [
    "aenderungen", "aufnahmen", "auftraege", "ausgaben", "besondere", "buchruecken", "buchseiten",
    "ereignisse", "exemplare", "fotos", "isbn_listen", "katalogantworten", "kennzahlen",
    "ki_antworten", "ki_aufrufe", "ki_eingaben", "ki_prompts", "korrekturen", "laeufe", "pakete",
    "rueckmeldungen", "sichtungen", "spuren", "standorte", "statusverlauf", "verarbeitet", "verkauf", "vorschlaege",
    "werke",
]


def test_eine_neue_tabelle_des_vertrags_faellt_auf():
    assert vertrag.tabellen() == GESICHERT


def test_eine_neue_tabelle_der_datenbank_faellt_auf():
    """Hier zählt die Liste in datenbank.py: Was fehlt, ließe jede Sicherung abbrechen."""
    sql = "\n".join(p.read_text(encoding="utf-8") for p in sorted(MIGRATIONEN.glob("*.sql")))
    angelegt = set(re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?(\w+)", sql, flags=re.I))
    assert angelegt | {"migrationen"} == set(datenbank.TABELLEN) | set(datenbank._OHNE)


def test_jede_tabelle_ist_nach_dem_import_gleich(quelle, neu):
    quelle.tabellen.anlegen("probe_a")
    for name in GESICHERT:
        quelle.tabellen.schemas["probe_a"][name] = erfunden.zeilen(name)
    datei = quelle.sichere()
    wiederherstellen.wiederherstellen(
        [datei], neu.orte, neu.tabellen, neu.datenbank, PASSWORT)
    assert sorted(neu.tabellen.schemas["probe_a"]) == GESICHERT
    for name in GESICHERT:
        assert neu.tabellen.schemas["probe_a"][name] == erfunden.zeilen(name), name
