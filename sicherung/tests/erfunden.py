"""Erfundene Zeilen zu jeder Tabelle des Vertrags, mit jedem Spaltentyp und leeren Werten."""
from datetime import UTC, datetime

import kolophon_contracts as vertrag


def _wert(tabelle: str, spalte: str, typ: str, i: int):
    return {
        "STRING": f"{tabelle}.{spalte}.{i} Ärger „€“\nКнига",
        "BOOLEAN": i % 2 == 0,
        "INT": i,
        "BIGINT": 2**40 + i,
        "DOUBLE": i / 7,
        "TIMESTAMP": datetime(2026, 11, 3, 12, 0, i, 123456 + i, tzinfo=UTC),
        "ARRAY<STRING>": [] if i % 2 else ["a", "ü", ""],
    }[typ]


def zeilen(tabelle: str, anzahl: int = 3) -> list[dict]:
    """In der zweiten Zeile sind alle freiwilligen Spalten leer."""
    return [
        {s["name"]: None if i == 1 and not s["pflicht"] else _wert(tabelle, s["name"], s["typ"], i)
         for s in vertrag.tabelle(tabelle)["spalten"]}
        for i in range(anzahl)
    ]
