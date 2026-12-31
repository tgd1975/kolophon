"""Eine Prüfsumme über den Inhalt einer Tabelle, unabhängig von Reihenfolge und Dateiformat."""
import hashlib
import json
from datetime import UTC, datetime


def _als_text(wert):
    if isinstance(wert, datetime):
        return wert.astimezone(UTC).isoformat()
    raise TypeError(f"Spalten dieser Art kennt der Vertrag nicht: {type(wert).__name__}")


def pruefsumme(zeilen: list[dict]) -> str:
    texte = sorted(json.dumps(z, sort_keys=True, default=_als_text, ensure_ascii=True) for z in zeilen)
    return hashlib.sha256("\n".join(texte).encode()).hexdigest()
