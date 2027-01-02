"""Die Tabellen einer Sammlung aus contracts/tabellen/, gelesen einmal je Lauf.

Geschrieben wird nur nach Schlüssel: Anhängen ohne Dubletten oder Abgleich mit dem Sollstand.
Was schon so dasteht, wird nicht noch einmal geschrieben; deshalb ändert ein zweiter Lauf nichts.
"""
from collections.abc import Iterable
from datetime import datetime
from functools import cache
from typing import Protocol

import kolophon_contracts as vertrag


class SchemaVeraltet(Exception):
    """Vorhandenen Tabellen fehlen Spalten des Vertrags. Die Meldung nennt nur Namen."""

    def __init__(self, fehlende: dict[str, list[dict]]):
        je_tabelle = "; ".join(
            f"{tabelle} ohne {', '.join(s['name'] for s in spalten)}"
            for tabelle, spalten in fehlende.items())
        pflicht = any(s["pflicht"] for spalten in fehlende.values() for s in spalten)
        abhilfe = ("Pflichtspalten lassen sich nicht ergänzen" if pflicht
                   else "Freiwillige Spalten ergänzt `kolophon-pipeline anpassen --ausfuehren`; "
                        "das braucht im echten Bestand eine Freigabe")
        super().__init__(f"Tabellen passen nicht zum Vertrag: {je_tabelle}. {abhilfe}.")


class Speicher(Protocol):
    """Anschluss an die Tabellen. Zeilen sind Wörterbücher mit allen Spalten."""

    def anlegen(self, schema: str) -> None: ...

    def lesen(self, schema: str, tabelle: str) -> list[dict]: ...

    def einfuegen(self, schema: str, tabelle: str, zeilen: list[dict]) -> None:
        """Nur Zeilen mit neuem Schlüssel."""

    def aendern(self, schema: str, tabelle: str, zeilen: list[dict]) -> None:
        """Nach Schlüssel einfügen oder ersetzen."""

    def loeschen(self, schema: str, tabelle: str, zeilen: list[dict]) -> None: ...

    def abfragen(self, schema: str, sql: str) -> list[dict]:
        """Eine Abfrage; `{tabelle}` im Text steht für die Tabelle dieses Schemas."""


_TYPEN = {
    "STRING": str,
    "BOOLEAN": bool,
    "INT": int,
    "BIGINT": int,
    "DOUBLE": float,
    "TIMESTAMP": datetime,
    "ARRAY<STRING>": list,
}


@cache
def _aufbau(tabelle: str) -> tuple[tuple[dict, ...], tuple[str, ...]]:
    """Spalten und Schlüssel. `vertrag.tabelle` kopiert bei jedem Aufruf, das summiert sich je Zeile."""
    definition = vertrag.tabelle(tabelle)
    return tuple(definition["spalten"]), tuple(definition["schluessel"])


def zeile(tabelle: str, werte: dict) -> dict:
    """Alle Spalten in der Reihenfolge des Vertrags, mit geprüften Typen."""
    spalten = _aufbau(tabelle)[0]
    if unbekannt := set(werte) - {s["name"] for s in spalten}:
        raise ValueError(f"{tabelle}: unbekannte Spalten {sorted(unbekannt)}")
    ergebnis = {}
    for spalte in spalten:
        name, typ = spalte["name"], _TYPEN[spalte["typ"]]
        wert = werte.get(name)
        if wert is None:
            if spalte["pflicht"]:
                raise ValueError(f"{tabelle}.{name} ist Pflicht")
        else:
            if typ is float and type(wert) is int:
                wert = float(wert)
            if typ is list:
                wert = list(wert)
                if not all(isinstance(x, str) for x in wert):
                    raise ValueError(f"{tabelle}.{name}: keine Liste von Texten")
            elif not isinstance(wert, typ) or (typ is int and isinstance(wert, bool)):
                raise ValueError(f"{tabelle}.{name}: falscher Typ {type(wert).__name__}")
            if typ is datetime and wert.utcoffset() is None:
                raise ValueError(f"{tabelle}.{name}: Zeit ohne Zeitzone")
        ergebnis[name] = wert
    return ergebnis


def schluessel(tabelle: str, werte: dict) -> tuple:
    return tuple(werte[s] for s in _aufbau(tabelle)[1])


class Tabellen:
    """Die Tabellen einer Sammlung während eines Laufs."""

    def __init__(self, speicher: Speicher, schema: str):
        self.speicher, self.schema = speicher, schema
        self.geaendert = False
        self._gelesen: dict[str, dict[tuple, dict]] = {}
        self._schluessel: dict[str, set[tuple]] = {}  # nur für `ergaenzen`

    def anlegen(self) -> None:
        self.speicher.anlegen(self.schema)

    def _stand(self, tabelle: str) -> dict[tuple, dict]:
        if tabelle not in self._gelesen:
            zeilen = (zeile(tabelle, z) for z in self.speicher.lesen(self.schema, tabelle))
            self._gelesen[tabelle] = {schluessel(tabelle, z): z for z in zeilen}
        return self._gelesen[tabelle]

    def lesen(self, tabelle: str) -> list[dict]:
        return [dict(z) for z in self._stand(tabelle).values()]

    def abfragen(self, sql: str) -> list[dict]:
        return self.speicher.abfragen(self.schema, sql)

    def anhaengen(self, tabelle: str, zeilen: Iterable[dict]) -> int:
        stand = self._stand(tabelle)
        neu: dict[tuple, dict] = {}
        for werte in zeilen:
            z = zeile(tabelle, werte)
            if (s := schluessel(tabelle, z)) not in stand:
                neu.setdefault(s, z)
        if neu:
            self.speicher.einfuegen(self.schema, tabelle, list(neu.values()))
            stand.update(neu)
            self.geaendert = True
        return len(neu)

    def ergaenzen(self, tabelle: str, zeilen: Iterable[dict]) -> int:
        """Wie `anhaengen`, liest aber nur die Schlüssel: für große Tabellen, die der Lauf nicht braucht.

        Nie beides für dieselbe Tabelle: `lesen` sähe die neuen Zeilen nicht.
        """
        zeilen = [zeile(tabelle, werte) for werte in zeilen]
        if not zeilen:
            return 0
        if tabelle not in self._schluessel:
            spalten = ", ".join(_aufbau(tabelle)[1])
            self._schluessel[tabelle] = {
                schluessel(tabelle, z) for z in self.abfragen(f"SELECT {spalten} FROM {{{tabelle}}}")}
        da = self._schluessel[tabelle]
        neu: dict[tuple, dict] = {}
        for z in zeilen:
            if (s := schluessel(tabelle, z)) not in da:
                neu.setdefault(s, z)
        if neu:
            self.speicher.einfuegen(self.schema, tabelle, list(neu.values()))
            da.update(neu)
            self.geaendert = True
        return len(neu)

    def abgleichen(self, tabelle: str, soll: Iterable[dict], *, loeschen: bool = True) -> None:
        """Danach stehen die Zeilen aus `soll` in der Tabelle, mit `loeschen` nur noch diese."""
        if vertrag.tabelle(tabelle)["anhaengen"]:
            raise ValueError(f"{tabelle} wird nur ergänzt")
        stand = self._stand(tabelle)
        ziel: dict[tuple, dict] = {}
        for werte in soll:
            z = zeile(tabelle, werte)
            s = schluessel(tabelle, z)
            if ziel.setdefault(s, z) != z:
                raise ValueError(f"{tabelle}: zwei verschiedene Zeilen zu einem Schlüssel")
        anders = [z for s, z in ziel.items() if stand.get(s) != z]
        weg = [z for s, z in stand.items() if s not in ziel] if loeschen else []
        if weg:
            self.speicher.loeschen(self.schema, tabelle, weg)
            for z in weg:
                del stand[schluessel(tabelle, z)]
        if anders:
            self.speicher.aendern(self.schema, tabelle, anders)
            stand.update({schluessel(tabelle, z): z for z in anders})
        self.geaendert = self.geaendert or bool(anders or weg)
