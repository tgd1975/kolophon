"""Die Kennzahlen des Konzepts: je Kennzahl eine SQL-Datei unter `sql/`, für das Dashboard wie
für die Tabelle `kennzahlen`. Jede liefert `(gruppe, wert)`."""
from pathlib import Path

from .tabellen import Tabellen

NAMEN = ("uebrig_je_kasten", "je_schritt", "ankauf_gescannt", "ankauf_angenommen", "besondere",
         "besondere_offen", "offene_pruefungen", "ki_kosten_usd", "trefferquote")
_ORDNER = Path(__file__).parent / "sql"


def abfrage(name: str) -> str:
    """SQL mit Platzhaltern `{tabelle}` für den vollen Namen jeder Tabelle."""
    return (_ORDNER / f"{name}.sql").read_text(encoding="utf-8")


def rechnen(tabellen: Tabellen) -> list[dict]:
    return [
        {"kennzahl": name, "gruppe": z["gruppe"], "wert": z["wert"]}
        for name in NAMEN for z in tabellen.abfragen(abfrage(name))
        if z["gruppe"] is not None
    ]
