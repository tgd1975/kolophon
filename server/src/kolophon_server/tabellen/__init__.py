"""Anschluss an die Tabellen der Pipeline. Derselbe SQL-Text mit benannten Parametern
(:name) läuft lokal über Spark Connect und später über den databricks-sql-connector.

Im SQL steht eine Tabelle als {name}; den dreiteiligen Namen setzt der Anschluss ein.
"""
import re
from collections.abc import Callable
from typing import Protocol

_PLATZ = re.compile(r"\{([a-z_]+)\}")


class Tabellen(Protocol):
    def lies(self, sammlung: str, sql: str, parameter: dict | None = None) -> list[dict]:
        """Zeilen mit Werten wie in den Zeilenschemas; Zeiten als Text mit Z."""

    def fehlt(self) -> str | None:
        """Was in der Umgebung fehlt, damit der Server starten kann."""


def mit_namen(sql: str, name: Callable[[str], str]) -> tuple[str, list[str]]:
    """Setzt die Namen ein und nennt die benutzten Tabellen."""
    benutzt: list[str] = []

    def ersetze(treffer):
        benutzt.append(treffer[1])
        return name(treffer[1])

    return _PLATZ.sub(ersetze, sql), benutzt
